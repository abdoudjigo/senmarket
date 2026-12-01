"""Enrichissement des données du module 0 (module 1, chapitre 1).

Lit la partition nettoyée (produits, avis, paiements) et fabrique les
quatre fichiers qui manquent pour faire tourner les bases :
  - stock.csv                  (PostgreSQL)
  - catalogue.jsonl            (MongoDB)
  - avis_commentaires.csv      (MongoDB)
  - paiements_references.csv   (PostgreSQL)

Le résultat est reproductible : même date, mêmes octets. La graine
aléatoire dérive de SENMARKET_SEED et de la date, jamais de l'heure.

Usage :
    PYTHONPATH=src python -m senmarket_bases.enrichissement --run-date 2026-10-29
"""
import argparse
import json
import logging
import os
import sys
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

journal = logging.getLogger(__name__)

# Ce fichier est dans module_1/src/senmarket_bases/ : la racine du projet
# (celle qui contient data/) est trois niveaux au-dessus.
RACINE_PROJET = Path(__file__).resolve().parents[3]
DOSSIER_PROCESSED = RACINE_PROJET / "data" / "processed"
DOSSIER_SORTIE = RACINE_PROJET / "module_1" / "bases_enriched"

# Commentaires d'avis : le texte doit rester cohérent avec la note.
COMMENTAIRES = {
    "negatif": [  # notes 1 et 2
        "Produit décevant, ne correspond pas à la description.",
        "Qualité médiocre, je ne recommande pas.",
        "Livraison trop longue et article abîmé à l'arrivée.",
        "Très déçu, l'article est tombé en panne rapidement.",
    ],
    "neutre": [  # note 3
        "Correct pour le prix, sans plus.",
        "Produit conforme mais rien d'exceptionnel.",
        "Moyen : ça fait le travail, sans surprise.",
    ],
    "positif": [  # notes 4 et 5
        "Très bon produit, conforme à la description.",
        "Livraison rapide et qualité au rendez-vous, je recommande.",
        "Excellent rapport qualité prix, très satisfait.",
        "Parfait, exactement ce que je cherchais.",
    ],
}

# Préfixe de la référence de transaction selon la méthode de paiement.
# Les espèces n'en ont pas : ce n'est pas une transaction électronique.
PREFIXES = {"wave": "WAV", "orange_money": "OM", "carte": "CB"}

COULEURS = ["rouge", "bleu", "vert", "jaune", "noir", "blanc", "orange"]
MATIERES = ["coton", "wax", "bazin", "lin"]


class ErreurEnrichissement(Exception):
    """Erreur d'enrichissement, avec un message clair pour l'utilisateur."""


def _generateur(date_execution):
    """Générateur aléatoire reproductible, dérivé de la graine et de la date."""
    graine = int(os.environ.get("SENMARKET_SEED", "42"))
    return np.random.default_rng([graine, int(date_execution.replace("-", ""))])


def _lire_partition(date_execution, dossier_processed):
    """Lit produits, avis et paiements ; erreur claire si la partition manque."""
    dossier = dossier_processed / f"date={date_execution}"
    if not dossier.is_dir():
        if dossier_processed.is_dir():
            disponibles = sorted(
                p.name.removeprefix("date=") for p in dossier_processed.glob("date=*")
            )
        else:
            disponibles = []
        raise ErreurEnrichissement(
            f"Partition {date_execution} introuvable dans {dossier_processed}. "
            f"Partitions disponibles : {', '.join(disponibles) or 'aucune'}."
        )
    tables = {}
    for nom in ("produits", "avis", "paiements"):
        fichier = dossier / f"{nom}.parquet"
        if not fichier.is_file():
            raise ErreurEnrichissement(f"Fichier manquant : {fichier}")
        # Tri explicite : l'ordre des lignes ne doit jamais dépendre du hasard.
        cle = {"produits": "produit_id", "avis": "avis_id", "paiements": "paiement_id"}[nom]
        tables[nom] = pd.read_parquet(fichier).sort_values(cle).reset_index(drop=True)
    return tables


def fabriquer_stock(produits, rng):
    """Stock par produit : normal, quelques ruptures, trois produits flash."""
    ids = produits["produit_id"].tolist()
    nb = len(ids)
    if nb < 5:
        raise ErreurEnrichissement(
            f"Il faut au moins 5 produits pour créer les cas flash et rupture, trouvé {nb}."
        )
    stock = rng.integers(20, 301, size=nb)  # la plupart : 20 à 300 unités
    positions = rng.permutation(nb)
    flash = positions[:3]  # trois produits flash, stock de 1 à 5
    nb_rupture = max(2, round(0.05 * nb))
    rupture = positions[3:3 + nb_rupture]  # produits en rupture, stock = 0
    stock[flash] = rng.integers(1, 6, size=3)
    stock[rupture] = 0
    return pd.DataFrame({"produit_id": ids, "stock": stock.astype(int)})


# --- Attributs du catalogue : un modèle de fiche par famille de produits ---

def _attributs_telephonie(rng):
    """Fiche téléphone : objet imbriqué specs."""
    return {
        "specs": {
            "ram_go": int(rng.choice([2, 4, 6, 8])),
            "stockage_go": int(rng.choice([64, 128, 256])),
        },
        "garantie_mois": 12,
    }


def _attributs_textile(rng):
    """Fiche textile : liste de couleurs."""
    nb_couleurs = int(rng.integers(1, 4))
    couleurs = rng.choice(COULEURS, size=nb_couleurs, replace=False).tolist()
    return {"matiere": str(rng.choice(MATIERES)), "couleurs": couleurs}


def _attributs_alimentaire(rng):
    """Fiche alimentaire : poids et conditionnement (sans champ origine)."""
    return {
        "poids_kg": int(rng.choice([1, 5, 10, 25, 50])),
        "conditionnement": str(rng.choice(["sac", "bidon", "carton"])),
    }


def _attributs_generique(rng):
    """Fiche générique : la garantie seulement."""
    return {"garantie_mois": int(rng.choice([0, 6, 12, 24]))}


def _modele_attributs(categorie):
    """Choisit le modèle de fiche d'après le nom de la catégorie."""
    texte = unicodedata.normalize("NFD", str(categorie).lower())
    texte = "".join(c for c in texte if unicodedata.category(c) != "Mn")  # sans accents
    if "telephon" in texte:
        return _attributs_telephonie
    if "tissu" in texte or "mode" in texte:
        return _attributs_textile
    if "aliment" in texte:
        return _attributs_alimentaire
    return _attributs_generique


def fabriquer_catalogue(produits, rng):
    """Un document par produit : identité + attributs variables."""
    documents = []
    for ligne in produits.itertuples():
        attributs = _modele_attributs(ligne.categorie)(rng)
        documents.append({
            "produit_id": ligne.produit_id,
            "nom": ligne.nom_produit,
            "categorie": ligne.categorie,
            "attributs": attributs,
        })
    return documents


def fabriquer_commentaires(avis, rng):
    """Un commentaire par avis, cohérent avec la note."""
    notes = avis["note"].to_numpy()
    commentaire = np.empty(len(avis), dtype=object)
    groupes = (
        ("negatif", notes <= 2),
        ("neutre", notes == 3),
        ("positif", notes >= 4),
    )
    for nom, masque in groupes:
        phrases = np.array(COMMENTAIRES[nom], dtype=object)
        choix = rng.integers(0, len(phrases), size=int(masque.sum()))
        commentaire[masque] = phrases[choix]
    return pd.DataFrame({"avis_id": avis["avis_id"], "commentaire": commentaire})


def fabriquer_references(paiements, date_execution):
    """Référence de transaction unique par méthode ; vide pour les espèces."""
    prefixe = paiements["methode_paiement"].map(PREFIXES)
    numero = paiements.groupby("methode_paiement").cumcount() + 1
    date_compacte = date_execution.replace("-", "")
    reference = prefixe + "-" + date_compacte + "-" + numero.astype(str).str.zfill(8)
    reference = reference.where(prefixe.notna(), "")  # espèces : vide
    return pd.DataFrame({
        "paiement_id": paiements["paiement_id"],
        "reference_transaction": reference,
    })


def _ecrire_atomique(chemin, contenu):
    """Écrit dans un fichier temporaire puis renomme : complet ou absent."""
    temporaire = chemin.with_name(chemin.name + ".tmp")
    temporaire.write_text(contenu, encoding="utf-8")
    os.replace(temporaire, chemin)


def enrichir(date_execution, dossier_processed=None, dossier_sortie=None):
    """Fabrique les quatre fichiers d'enrichissement pour une partition.

    Tout est calculé en mémoire d'abord ; on n'écrit qu'à la fin, pour ne
    jamais laisser une sortie à moitié faite en cas d'erreur.
    Renvoie le dossier de sortie.
    """
    dossier_processed = Path(dossier_processed or DOSSIER_PROCESSED)
    dossier_sortie = Path(dossier_sortie or DOSSIER_SORTIE)

    tables = _lire_partition(date_execution, dossier_processed)
    rng = _generateur(date_execution)

    # L'ordre des appels fixe la suite des tirages : ne pas le changer.
    stock = fabriquer_stock(tables["produits"], rng)
    catalogue = fabriquer_catalogue(tables["produits"], rng)
    commentaires = fabriquer_commentaires(tables["avis"], rng)
    references = fabriquer_references(tables["paiements"], date_execution)

    dossier = dossier_sortie / f"date={date_execution}"
    dossier.mkdir(parents=True, exist_ok=True)
    _ecrire_atomique(dossier / "stock.csv", stock.to_csv(index=False, lineterminator="\n"))
    lignes_json = [json.dumps(doc, ensure_ascii=False, sort_keys=True) for doc in catalogue]
    _ecrire_atomique(dossier / "catalogue.jsonl", "\n".join(lignes_json) + "\n")
    _ecrire_atomique(
        dossier / "avis_commentaires.csv",
        commentaires.to_csv(index=False, lineterminator="\n"),
    )
    _ecrire_atomique(
        dossier / "paiements_references.csv",
        references.to_csv(index=False, lineterminator="\n"),
    )

    journal.info("Produits : %d | ruptures : %d | produits flash : %d",
                 len(stock), int((stock["stock"] == 0).sum()),
                 int(stock["stock"].between(1, 5).sum()))
    journal.info("Avis commentés : %d | références non vides : %d",
                 len(commentaires), int((references["reference_transaction"] != "").sum()))
    journal.info("Fichiers écrits dans %s", dossier)
    return dossier


def main():
    """Point d'entrée en ligne de commande."""
    parseur = argparse.ArgumentParser(description="Enrichit une partition du module 0.")
    parseur.add_argument("--run-date", required=True, help="Date de la partition, AAAA-MM-JJ")
    arguments = parseur.parse_args()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    try:
        enrichir(arguments.run_date)
    except ErreurEnrichissement as erreur:
        print(f"ERREUR : {erreur}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Chargeur MongoDB de SenMarket (module 1, chapitre 3).

Charge deux collections dans une base dédiée à la partition :
  - produits : une fiche par produit, attributs de forme variable
               (source : catalogue.jsonl produit par l'enrichissement) ;
  - avis     : un document par avis, avec son commentaire, rattaché à un
               produit par produit_id (source : avis.parquet + commentaires).

Le stock et les prix payés restent dans PostgreSQL : les copier ici
créerait deux vérités qui divergent.

Garanties :
  - idempotent : relancer remplace le contenu, aucun doublon ;
  - complet ou absent : chargement dans une collection temporaire, vérifiée,
    puis renommée d'un coup (un plantage laisse l'ancienne collection intacte) ;
  - vérifié : comptes et somme des notes comparés à la source.

Usage :
    PYTHONPATH=src python -m senmarket_bases.charger_mongo \\
        --run-date 2026-10-29 --base principal
"""
import argparse
import json
import logging
import re
import sys
from pathlib import Path

import pandas as pd
from pymongo.errors import PyMongoError

from senmarket_bases.connexions import ErreurConnexion, client_mongo
from senmarket_bases.enrichissement import DOSSIER_PROCESSED, DOSSIER_SORTIE

journal = logging.getLogger(__name__)


class ErreurChargementMongo(Exception):
    """Erreur de chargement MongoDB, avec un message clair."""


# Validateurs $jsonSchema : MongoDB refuse un document qui ne les respecte pas.
# Les attributs varient selon le produit, donc aucun n'est obligatoire ;
# mais s'ils sont présents, ils doivent avoir le bon type (nombre, pas texte).
_ENTIER = ["int", "long"]
VALIDATEURS = {
    "produits": {"$jsonSchema": {
        "bsonType": "object",
        "required": ["produit_id", "nom", "categorie", "attributs"],
        "properties": {
            "produit_id": {"bsonType": "string"},
            "nom": {"bsonType": "string"},
            "categorie": {"bsonType": "string"},
            "attributs": {
                "bsonType": "object",
                "properties": {
                    "garantie_mois": {"bsonType": _ENTIER},
                    "poids_kg": {"bsonType": _ENTIER},
                    "specs": {
                        "bsonType": "object",
                        "properties": {
                            "ram_go": {"bsonType": _ENTIER},
                            "stockage_go": {"bsonType": _ENTIER},
                        },
                    },
                },
            },
        },
    }},
    "avis": {"$jsonSchema": {
        "bsonType": "object",
        "required": ["avis_id", "produit_id", "note", "commentaire"],
        "properties": {
            "avis_id": {"bsonType": "string"},
            "produit_id": {"bsonType": "string"},
            "note": {"bsonType": _ENTIER, "minimum": 1, "maximum": 5},
            "commentaire": {"bsonType": "string"},
        },
    }},
}


def _valider_base(base):
    """Le nom de base est utilisé tel quel côté MongoDB : identifiants simples seulement."""
    if not re.fullmatch(r"[a-z][a-z0-9_]*", base):
        raise ErreurChargementMongo(
            f"Nom de base invalide : {base!r} (lettres minuscules, chiffres et _ seulement)."
        )


def _preparer(date_execution, dossier_processed, dossier_enrichi):
    """Lit les sources et construit les documents en mémoire. N'écrit rien dans MongoDB."""
    dossier_enr = dossier_enrichi / f"date={date_execution}"
    fichier_catalogue = dossier_enr / "catalogue.jsonl"
    fichier_commentaires = dossier_enr / "avis_commentaires.csv"
    if not fichier_catalogue.is_file() or not fichier_commentaires.is_file():
        raise ErreurChargementMongo(
            f"Fichiers d'enrichissement absents dans {dossier_enr}. "
            f"Lance d'abord : python -m senmarket_bases.enrichissement --run-date {date_execution}"
        )
    fichier_avis = dossier_processed / f"date={date_execution}" / "avis.parquet"
    if not fichier_avis.is_file():
        disponibles = (
            sorted(p.name.removeprefix("date=") for p in dossier_processed.glob("date=*"))
            if dossier_processed.is_dir() else []
        )
        raise ErreurChargementMongo(
            f"Partition {date_execution} introuvable dans {dossier_processed}. "
            f"Partitions disponibles : {', '.join(disponibles) or 'aucune'}."
        )

    # Produits : une ligne JSON = un document.
    produits = [
        json.loads(ligne)
        for ligne in fichier_catalogue.read_text(encoding="utf-8").splitlines()
        if ligne.strip()
    ]

    # Avis : table du module 0 + commentaires de l'enrichissement.
    avis = pd.read_parquet(fichier_avis).merge(
        pd.read_csv(fichier_commentaires), on="avis_id", how="left"
    )
    if avis["commentaire"].isna().any():
        raise ErreurChargementMongo("Certains avis n'ont pas de commentaire.")
    documents_avis = [
        {
            "avis_id": ligne.avis_id,
            "client_id": ligne.client_id,
            "produit_id": ligne.produit_id,
            "commande_id": ligne.commande_id,
            "note": int(ligne.note),
            "date_avis": str(ligne.date_avis),
            "commentaire": ligne.commentaire,
        }
        for ligne in avis.itertuples(index=False)
    ]
    return produits, documents_avis


def _remplacer_collection(base, nom, documents, champ_unique,
                         somme_notes_attendue=None, validateur=None):
    """Charge, vérifie, puis remplace la collection d'un seul coup.

    1. chargement dans nom_tmp ; 2. index unique sur le champ d'identité ;
    3. vérification ; 4. renommage nom_tmp -> nom (l'ancienne est supprimée).
    En cas d'écart, la collection temporaire est supprimée et l'ancienne reste intacte.
    """
    temporaire = f"{nom}_tmp"
    base[temporaire].drop()
    try:
        if validateur is not None:
            # Le validateur est posé sur la collection temporaire : il suit le renommage.
            base.create_collection(temporaire, validator=validateur, validationAction="error")
        if documents:
            base[temporaire].insert_many(documents)
        base[temporaire].create_index(champ_unique, unique=True)

        reel = base[temporaire].count_documents({})
        ecarts = []
        if reel != len(documents):
            ecarts.append(f"{nom} : {len(documents)} documents attendus, {reel} en base")
        if somme_notes_attendue is not None:
            resultat = list(base[temporaire].aggregate(
                [{"$group": {"_id": None, "somme": {"$sum": "$note"}}}]))
            somme_reelle = resultat[0]["somme"] if resultat else 0
            if somme_reelle != somme_notes_attendue:
                ecarts.append(
                    f"{nom}.note : somme attendue {somme_notes_attendue}, en base {somme_reelle}")
        if ecarts:
            raise ErreurChargementMongo("Vérification échouée, ancienne collection conservée : "
                                        + " ; ".join(ecarts))
        journal.info("%-8s source=%6d base=%6d ok", nom, len(documents), reel)
        base[temporaire].rename(nom, dropTarget=True)  # remplacement d'un coup
    except BaseException:
        base[temporaire].drop()  # jamais de collection temporaire oubliée
        raise


def charger(date_execution, base_nom, dossier_processed=None, dossier_enrichi=None):
    """Charge produits et avis dans la base senmarket_<base_nom>."""
    _valider_base(base_nom)
    dossier_processed = Path(dossier_processed or DOSSIER_PROCESSED)
    dossier_enrichi = Path(dossier_enrichi or DOSSIER_SORTIE)

    produits, avis = _preparer(date_execution, dossier_processed, dossier_enrichi)
    somme_notes = sum(doc["note"] for doc in avis)

    client = client_mongo()
    try:
        base = client[f"senmarket_{base_nom}"]
        _remplacer_collection(base, "produits", produits, "produit_id",
                             validateur=VALIDATEURS["produits"])
        _remplacer_collection(base, "avis", avis, "avis_id",
                             somme_notes_attendue=somme_notes,
                             validateur=VALIDATEURS["avis"])
    except PyMongoError as exc:
        raise ErreurChargementMongo(f"MongoDB a refusé l'opération : {exc}") from exc
    finally:
        client.close()


def main():
    """Point d'entrée en ligne de commande."""
    parseur = argparse.ArgumentParser(description="Charge produits et avis dans MongoDB.")
    parseur.add_argument("--run-date", required=True, help="Date de la partition, AAAA-MM-JJ")
    parseur.add_argument("--base", required=True, help="principal ou volume")
    arguments = parseur.parse_args()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    try:
        charger(arguments.run_date, arguments.base)
    except (ErreurChargementMongo, ErreurConnexion) as erreur:
        print(f"ERREUR : {erreur}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

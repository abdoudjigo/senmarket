"""Nettoyage des CSV bruts : corriger ce qui est certain, étiqueter ce qui reste utilisable,
mettre en quarantaine le reste.

Règle d'or : aucune ligne n'est jamais perdue en silence (brut = accepté + rejeté).

Utilisation : python -m module_0.nettoyage --run-date 2026-10-29
"""
import argparse
import shutil

import pandas as pd

from module_0 import chemins

# Un prix au-dessus de ce seuil est considéré comme aberrant (outlier)
PRIX_MAX = 1_000_000

# Colonnes obligatoires de chaque table : si l'une manque dans le CSV, on arrête tout
COLONNES = {
    "clients": ["client_id", "nom_client", "email", "telephone", "ville", "region", "date_inscription"],
    "vendeurs": ["vendeur_id", "nom_vendeur", "ville", "region"],
    "produits": ["produit_id", "nom_produit", "categorie", "vendeur_id", "prix_catalogue_xof", "actif"],
    "commandes": ["commande_id", "client_id", "date_commande", "statut"],
    "lignes_commande": ["ligne_commande_id", "commande_id", "produit_id", "quantite",
                        "prix_unitaire_xof", "montant_xof"],
    "paiements": ["paiement_id", "commande_id", "methode_paiement", "statut_paiement",
                  "montant_xof", "date_paiement"],
    "avis": ["avis_id", "client_id", "produit_id", "commande_id", "note", "date_avis"],
    "navigation": ["evenement_id", "session_id", "client_id", "produit_id",
                   "type_evenement", "date_evenement"],
}


# ---------- petites fonctions réutilisables (une seule responsabilité, aucune lecture de fichier) ----------
def clean_montant(s: pd.Series) -> pd.Series:
    """Transforme '45 000 FCFA', '45.000 XOF' ou '45000 F CFA' en 45000. Illisible -> valeur absente.
    Limite : on ne garde que les chiffres, donc un décimal comme '12.5' deviendrait 125."""
    chiffres = s.astype("string").str.replace(r"\D", "", regex=True).replace("", pd.NA)
    return pd.to_numeric(chiffres, errors="coerce").astype("Int64")


def marquer(motifs: pd.Series, masque, motif: str) -> None:
    """Ajoute un motif de rejet sur les lignes sélectionnées par le masque.
    Si une ligne a déjà un motif, on empile avec un point-virgule."""
    masque = pd.Series(masque, index=motifs.index).fillna(False).astype(bool)
    motifs.loc[masque] = motifs.loc[masque].map(lambda m: f"{m};{motif}" if m else motif)


def controler_cle(brut, cle, motifs):
    """Contrôle de la clé primaire :
    - copie exacte d'une ligne déjà vue -> on garde la première, les copies sont rejetées
    - même clé mais contenu différent -> aucune règle ne permet de choisir, on rejette toutes les occurrences
    - clé absente -> rejet."""
    exact = brut.duplicated(keep="first")
    marquer(motifs, exact, "doublon_exact")
    conflit = brut.loc[~exact, cle].duplicated(keep=False).reindex(brut.index, fill_value=False)
    marquer(motifs, conflit, "cle_primaire_conflit")
    marquer(motifs, brut[cle].isna(), "cle_primaire_absente")


def fk_invalide(serie, parents_ok, facultatif=False):
    """Vrai quand la ligne parente n'existe pas (ou a été rejetée, c'est la cascade).
    Si la clé étrangère est facultative, une valeur vide est acceptée."""
    ko = ~serie.isin(parents_ok)
    return ko & serie.notna() if facultatif else ko


def separer(brut, net, motifs):
    """Sépare les lignes acceptées (version nettoyée) des lignes rejetées (version BRUTE + motif).
    On garde la version brute des rejets pour pouvoir comprendre ce qui s'est passé."""
    ko = motifs != ""
    return net[~ko].reset_index(drop=True), brut[ko].assign(raison_rejet=motifs[ko]).reset_index(drop=True)


def nouveau(brut):
    """Point de départ de chaque nettoyage : une copie de travail et une colonne de motifs vide."""
    return brut.copy(), pd.Series("", index=brut.index, dtype=object)


# ---------- une fonction de nettoyage par table ----------
def nettoyer_clients(brut):
    net, motifs = nouveau(brut)
    controler_cle(brut, "client_id", motifs)
    # Valeur manquante mais ligne utilisable : on étiquette au lieu de rejeter
    net["nom_client"] = brut["nom_client"].fillna("Inconnu")
    net["ville"] = brut["ville"].fillna("Inconnue")
    net["region"] = brut["region"].fillna("Inconnue")
    d = pd.to_datetime(brut["date_inscription"], errors="coerce")
    marquer(motifs, d.isna(), "date_invalide:date_inscription")
    net["date_inscription"] = d.dt.date
    return separer(brut, net, motifs)


def nettoyer_vendeurs(brut):
    net, motifs = nouveau(brut)
    controler_cle(brut, "vendeur_id", motifs)
    return separer(brut, net, motifs)


def nettoyer_produits(brut, vendeurs_ok):
    net, motifs = nouveau(brut)
    controler_cle(brut, "produit_id", motifs)
    net["prix_catalogue_xof"] = pd.to_numeric(brut["prix_catalogue_xof"], errors="coerce").astype("Int64")
    p = net["prix_catalogue_xof"]
    marquer(motifs, p.isna() | (p <= 0), "prix_catalogue_non_positif_ou_invalide")
    marquer(motifs, p > PRIX_MAX, "prix_catalogue_outlier")
    marquer(motifs, fk_invalide(brut["vendeur_id"], vendeurs_ok), "cle_etrangere_invalide:vendeur_id")
    net["actif"] = brut["actif"] == "True"
    return separer(brut, net, motifs)


def nettoyer_commandes(brut, clients_ok, run_date):
    net, motifs = nouveau(brut)
    controler_cle(brut, "commande_id", motifs)
    d = pd.to_datetime(brut["date_commande"], errors="coerce")
    marquer(motifs, d.isna(), "date_invalide:date_commande")
    # Une date après le jour d'exécution est impossible et on ne peut pas deviner la vraie : quarantaine
    marquer(motifs, d > pd.Timestamp(run_date), "date_future:date_commande")
    marquer(motifs, fk_invalide(brut["client_id"], clients_ok), "cle_etrangere_invalide:client_id")
    net["date_commande"] = d.dt.date
    return separer(brut, net, motifs)


def nettoyer_lignes(brut, commandes_ok, produits_ok):
    net, motifs = nouveau(brut)
    controler_cle(brut, "ligne_commande_id", motifs)
    qte = pd.to_numeric(brut["quantite"], errors="coerce")
    prix = pd.to_numeric(brut["prix_unitaire_xof"], errors="coerce")
    marquer(motifs, qte.isna() | (qte <= 0), "quantite_invalide")
    marquer(motifs, prix.isna() | (prix <= 0), "prix_unitaire_invalide")
    marquer(motifs, prix > PRIX_MAX, "prix_unitaire_outlier")
    # Montant attendu = quantité x prix. S'il manque ou est écrit en texte, on le retrouve avec certitude : on corrige
    attendu = (qte * prix).round().astype("Int64")
    montant = clean_montant(brut["montant_xof"]).fillna(attendu)
    marquer(motifs, (montant != attendu) & (qte > 0), "montant_incoherent")
    marquer(motifs, fk_invalide(brut["commande_id"], commandes_ok), "cle_etrangere_invalide:commande_id")
    marquer(motifs, fk_invalide(brut["produit_id"], produits_ok), "cle_etrangere_invalide:produit_id")
    net["quantite"], net["prix_unitaire_xof"], net["montant_xof"] = (
        qte.astype("Int64"), prix.astype("Int64"), montant)
    return separer(brut, net, motifs)


def nettoyer_paiements(brut, commandes_ok):
    net, motifs = nouveau(brut)
    controler_cle(brut, "paiement_id", motifs)
    m = pd.to_numeric(brut["montant_xof"], errors="coerce")
    marquer(motifs, m.isna() | (m < 0), "montant_paiement_invalide")
    d = pd.to_datetime(brut["date_paiement"], errors="coerce")
    marquer(motifs, d.isna(), "date_invalide:date_paiement")
    marquer(motifs, fk_invalide(brut["commande_id"], commandes_ok), "cle_etrangere_invalide:commande_id")
    net["montant_xof"], net["date_paiement"] = m.astype("Int64"), d.dt.date
    return separer(brut, net, motifs)


def nettoyer_avis(brut, clients_ok, produits_ok, commandes_ok):
    net, motifs = nouveau(brut)
    controler_cle(brut, "avis_id", motifs)
    note = pd.to_numeric(brut["note"], errors="coerce")
    marquer(motifs, note.isna() | (note < 1) | (note > 5), "note_hors_intervalle")
    d = pd.to_datetime(brut["date_avis"], errors="coerce")
    marquer(motifs, d.isna(), "date_invalide:date_avis")
    marquer(motifs, fk_invalide(brut["client_id"], clients_ok), "cle_etrangere_invalide:client_id")
    marquer(motifs, fk_invalide(brut["produit_id"], produits_ok), "cle_etrangere_invalide:produit_id")
    marquer(motifs, fk_invalide(brut["commande_id"], commandes_ok), "cle_etrangere_invalide:commande_id")
    net["note"], net["date_avis"] = note.astype("Int64"), d.dt.date
    return separer(brut, net, motifs)


def nettoyer_navigation(brut, clients_ok, produits_ok):
    net, motifs = nouveau(brut)
    controler_cle(brut, "evenement_id", motifs)
    d = pd.to_datetime(brut["date_evenement"], errors="coerce")
    marquer(motifs, d.isna(), "date_invalide:date_evenement")
    # client_id et produit_id sont facultatifs en navigation (sessions anonymes)
    marquer(motifs, fk_invalide(brut["client_id"], clients_ok, facultatif=True), "cle_etrangere_invalide:client_id")
    marquer(motifs, fk_invalide(brut["produit_id"], produits_ok, facultatif=True), "cle_etrangere_invalide:produit_id")
    net["date_evenement"] = d
    return separer(brut, net, motifs)


# ---------- orchestration du nettoyage (tout se passe en mémoire) ----------
def lire_raw(run_date):
    """Lit les 8 CSV bruts. Échoue proprement avec un message clair si la partition,
    un fichier ou une colonne obligatoire est absent."""
    dossier = chemins.raw(run_date)
    if not dossier.exists():
        dispo = sorted(p.name for p in chemins.DATA.glob("raw/date=*"))
        raise SystemExit(f"Partition {dossier.name} introuvable. Disponibles : {dispo}")
    tables = {}
    for nom in chemins.TABLES:
        f = dossier / f"{nom}.csv"
        if not f.exists():
            raise SystemExit(f"Fichier manquant : {f}")
        # On lit tout en texte : c'est le nettoyage qui décide des types
        df = pd.read_csv(f, dtype=str)
        absentes = [c for c in COLONNES[nom] if c not in df.columns]
        if absentes:
            raise SystemExit(f"{f.name} : colonne(s) obligatoire(s) absente(s) {absentes}")
        tables[nom] = df
    return tables


def nettoyer(tables, run_date):
    """Nettoie les tables dans l'ordre des dépendances : les parents d'abord.
    Une ligne fille n'est valide que si sa ligne parente a été acceptée : c'est la cascade."""
    p, r = {}, {}
    p["clients"], r["clients"] = nettoyer_clients(tables["clients"])
    p["vendeurs"], r["vendeurs"] = nettoyer_vendeurs(tables["vendeurs"])
    p["produits"], r["produits"] = nettoyer_produits(tables["produits"], p["vendeurs"]["vendeur_id"])
    p["commandes"], r["commandes"] = nettoyer_commandes(tables["commandes"], p["clients"]["client_id"], run_date)
    p["lignes_commande"], r["lignes_commande"] = nettoyer_lignes(
        tables["lignes_commande"], p["commandes"]["commande_id"], p["produits"]["produit_id"])
    p["paiements"], r["paiements"] = nettoyer_paiements(tables["paiements"], p["commandes"]["commande_id"])
    p["avis"], r["avis"] = nettoyer_avis(
        tables["avis"], p["clients"]["client_id"], p["produits"]["produit_id"], p["commandes"]["commande_id"])
    p["navigation"], r["navigation"] = nettoyer_navigation(
        tables["navigation"], p["clients"]["client_id"], p["produits"]["produit_id"])
    return p, r


def construire_bilans(tables, propres, rejetes):
    """Construit le bilan par table (brut / accepté / rejeté) et le décompte par motif.
    Vérifie l'invariant brut = accepté + rejeté : s'il est violé, on s'arrête."""
    bilan = pd.DataFrame(
        [(t, len(tables[t]), len(propres[t]), len(rejetes[t])) for t in chemins.TABLES],
        columns=["table", "brut", "accepte", "rejete"])
    if not (bilan["brut"] == bilan["accepte"] + bilan["rejete"]).all():
        raise SystemExit(f"Invariant brut = accepté + rejeté violé :\n{bilan}")
    lignes = []
    for t, rej in rejetes.items():
        if len(rej):
            # Une ligne peut cumuler plusieurs motifs séparés par ';' : on les compte un par un
            compte = rej["raison_rejet"].str.split(";").explode().value_counts()
            lignes += [(t, motif, int(n)) for motif, n in compte.items()]
    return bilan, pd.DataFrame(lignes, columns=["table", "motif", "nb_lignes"])


def publier(final, remplir):
    """Écrit d'abord dans un dossier temporaire, puis le renomme : on ne voit jamais
    un dossier de sortie à moitié écrit, même si le programme plante au milieu."""
    tmp = final.with_name(final.name + ".tmp")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    remplir(tmp)
    if final.exists():
        shutil.rmtree(final)
    tmp.rename(final)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run-date", required=True)
    a = ap.parse_args(argv)

    # 1. Tout se calcule en mémoire, avant d'écrire quoi que ce soit
    tables = lire_raw(a.run_date)
    propres, rejetes = nettoyer(tables, a.run_date)
    bilan, motifs = construire_bilans(tables, propres, rejetes)

    # 2. Ensuite seulement on écrit les sorties
    def ecrire_processed(d):
        for nom, df in propres.items():
            df.to_csv(d / f"{nom}.csv", index=False)
            df.to_parquet(d / f"{nom}.parquet", index=False)

    def ecrire_rejected(d):
        for nom, df in rejetes.items():
            df.to_csv(d / f"{nom}_rejetes.csv", index=False)
        bilan.to_csv(d / "bilan_nettoyage.csv", index=False)
        motifs.to_csv(d / "motifs_rejet.csv", index=False)

    publier(chemins.processed(a.run_date), ecrire_processed)
    publier(chemins.rejected(a.run_date), ecrire_rejected)
    print(bilan.to_string(index=False))


if __name__ == "__main__":
    main()

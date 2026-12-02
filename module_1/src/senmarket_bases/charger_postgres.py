"""Chargeur PostgreSQL de SenMarket (module 1, chapitre 2.2).

Lit les 8 tables Parquet du module 0 et les 3 fichiers d'enrichissement
(stock, commentaires, références de transaction), puis les charge dans un
schéma PostgreSQL.

Quatre garanties :
  - rapide     : COPY (un flux), jamais un INSERT par ligne ;
  - idempotent : TRUNCATE puis COPY, relancer laisse la base identique ;
  - atomique   : tout se passe dans UNE transaction, un échec annule tout ;
  - vérifié    : comptes et sommes de montants comparés aux Parquet avant COMMIT.

Usage :
    PYTHONPATH=src python -m senmarket_bases.charger_postgres \\
        --run-date 2026-10-29 --schema principal
"""
import argparse
import logging
import re
import sys
import time
from pathlib import Path

import pandas as pd
import psycopg
from psycopg import sql

from senmarket_bases.connexions import ErreurConnexion, connexion_postgres
from senmarket_bases.enrichissement import DOSSIER_PROCESSED, DOSSIER_SORTIE

journal = logging.getLogger(__name__)

# Ordre des dépendances : un parent est chargé avant ses enfants.
ORDRE = [
    "clients", "vendeurs", "produits", "commandes",
    "lignes_commande", "paiements", "avis", "navigation",
]

# Colonnes facultatives : un texte vide du fichier devient NULL dans la base.
# (UNIQUE accepte plusieurs NULL mais refuse deux textes vides identiques.)
FACULTATIVES = {
    "clients": ["email", "telephone"],
    "navigation": ["client_id", "produit_id"],
    "paiements": ["reference_transaction"],
}

# Colonnes dont la somme doit être identique entre le Parquet et la base.
SOMMES = {"lignes_commande": "montant_xof", "paiements": "montant_xof"}


class ErreurChargement(Exception):
    """Erreur de chargement, avec un message clair pour l'utilisateur."""


def _valider_schema(schema):
    """Le nom du schéma est inséré dans du SQL : on n'accepte que des identifiants simples."""
    if not re.fullmatch(r"[a-z_][a-z0-9_]*", schema):
        raise ErreurChargement(
            f"Nom de schéma invalide : {schema!r} (lettres minuscules, chiffres et _ seulement)."
        )


def _vide_en_null(serie):
    """Remplace les textes vides par des valeurs absentes (NULL)."""
    return serie.mask(serie.fillna("x") == "", None)


def _preparer(date_execution, dossier_processed, dossier_enrichi):
    """Lit tout et fusionne en mémoire. N'écrit rien dans la base.

    Calculer d'abord, écrire ensuite : une erreur de lecture ne touche
    jamais la base.
    """
    dossier = dossier_processed / f"date={date_execution}"
    if not dossier.is_dir():
        disponibles = (
            sorted(p.name.removeprefix("date=") for p in dossier_processed.glob("date=*"))
            if dossier_processed.is_dir() else []
        )
        raise ErreurChargement(
            f"Partition {date_execution} introuvable dans {dossier_processed}. "
            f"Partitions disponibles : {', '.join(disponibles) or 'aucune'}."
        )
    dossier_enr = dossier_enrichi / f"date={date_execution}"
    if not dossier_enr.is_dir():
        raise ErreurChargement(
            f"Fichiers d'enrichissement absents : {dossier_enr}. "
            f"Lance d'abord : python -m senmarket_bases.enrichissement --run-date {date_execution}"
        )

    tables = {}
    for nom in ORDRE:
        fichier = dossier / f"{nom}.parquet"
        if not fichier.is_file():
            raise ErreurChargement(f"Fichier Parquet manquant : {fichier}")
        tables[nom] = pd.read_parquet(fichier)

    # Fusion des colonnes ajoutées par l'enrichissement (chapitre 1).
    stock = pd.read_csv(dossier_enr / "stock.csv")
    tables["produits"] = tables["produits"].merge(stock, on="produit_id", how="left")
    if tables["produits"]["stock"].isna().any():
        raise ErreurChargement("Certains produits n'ont pas de stock dans stock.csv.")

    commentaires = pd.read_csv(dossier_enr / "avis_commentaires.csv")
    tables["avis"] = tables["avis"].merge(commentaires, on="avis_id", how="left")
    if tables["avis"]["commentaire"].isna().any():
        raise ErreurChargement("Certains avis n'ont pas de commentaire.")

    references = pd.read_csv(
        dossier_enr / "paiements_references.csv", dtype=str, keep_default_na=False
    )
    tables["paiements"] = tables["paiements"].merge(references, on="paiement_id", how="left")
    if tables["paiements"]["reference_transaction"].isna().any():
        raise ErreurChargement("Certains paiements n'ont pas de ligne dans paiements_references.csv.")

    for nom, colonnes in FACULTATIVES.items():
        for colonne in colonnes:
            tables[nom][colonne] = _vide_en_null(tables[nom][colonne])
    return tables


def _vers_lignes(df):
    """Transforme un DataFrame en lignes Python ; les valeurs absentes deviennent None (NULL)."""
    objets = df.astype(object).where(df.notna(), None)
    return objets.itertuples(index=False, name=None)


def _copier_table(curseur, schema, nom, df):
    """Charge une table avec COPY : un seul flux de lignes vers PostgreSQL."""
    colonnes = sql.SQL(", ").join(sql.Identifier(c) for c in df.columns)
    requete = sql.SQL("COPY {} ({}) FROM STDIN").format(sql.Identifier(schema, nom), colonnes)
    with curseur.copy(requete) as copie:
        for ligne in _vers_lignes(df):
            copie.write_row(ligne)


def _verifier(curseur, schema, tables):
    """Compare comptes et sommes avec les Parquet. Lève une erreur au moindre écart.

    Appelée AVANT le COMMIT : un écart annule tout le chargement.
    """
    ecarts = []
    for nom in ORDRE:
        attendu = len(tables[nom])
        reel = curseur.execute(
            sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(schema, nom))
        ).fetchone()[0]
        etat = "ok" if attendu == reel else "ÉCART"
        journal.info("%-16s parquet=%7d base=%7d %s", nom, attendu, reel, etat)
        if attendu != reel:
            ecarts.append(f"{nom} : {attendu} lignes attendues, {reel} en base")
        if nom in SOMMES:
            colonne = SOMMES[nom]
            somme_attendue = int(tables[nom][colonne].sum())
            somme_reelle = int(curseur.execute(
                sql.SQL("SELECT coalesce(sum({}), 0) FROM {}").format(
                    sql.Identifier(colonne), sql.Identifier(schema, nom))
            ).fetchone()[0])
            if somme_attendue != somme_reelle:
                ecarts.append(
                    f"{nom}.{colonne} : somme attendue {somme_attendue}, en base {somme_reelle}"
                )
    if ecarts:
        raise ErreurChargement("Vérification échouée, chargement annulé : " + " ; ".join(ecarts))


def charger(date_execution, schema, dossier_processed=None, dossier_enrichi=None):
    """Charge une partition dans le schéma indiqué, en une seule transaction."""
    _valider_schema(schema)
    dossier_processed = Path(dossier_processed or DOSSIER_PROCESSED)
    dossier_enrichi = Path(dossier_enrichi or DOSSIER_SORTIE)

    tables = _preparer(date_execution, dossier_processed, dossier_enrichi)

    debut = time.perf_counter()
    en_cours = "(vidage)"
    try:
        # "with connexion" : COMMIT si tout va bien, ROLLBACK à la moindre exception.
        with connexion_postgres() as connexion:
            with connexion.cursor() as curseur:
                # Vider les 8 tables d'un coup : relancer repart toujours de zéro.
                curseur.execute(sql.SQL("TRUNCATE {}").format(
                    sql.SQL(", ").join(sql.Identifier(schema, nom) for nom in ORDRE)))
                for nom in ORDRE:
                    en_cours = nom
                    _copier_table(curseur, schema, nom, tables[nom])
                en_cours = "(vérification)"
                _verifier(curseur, schema, tables)
    except (psycopg.errors.UndefinedTable, psycopg.errors.InvalidSchemaName) as exc:
        raise ErreurChargement(
            f"Le schéma {schema!r} ou ses tables n'existent pas. "
            f"Crée-les d'abord avec sql/01_schema.sql (psql -v schema={schema})."
        ) from exc
    except (psycopg.errors.IntegrityError, psycopg.errors.DataError) as exc:
        raise ErreurChargement(
            f"Table {en_cours} : donnée refusée par PostgreSQL, rien n'a été chargé. "
            f"Détail : {str(exc).splitlines()[0]}"
        ) from exc
    journal.info("Chargement terminé en %.1f s (schéma %s)", time.perf_counter() - debut, schema)


def main():
    """Point d'entrée en ligne de commande."""
    parseur = argparse.ArgumentParser(description="Charge une partition dans PostgreSQL.")
    parseur.add_argument("--run-date", required=True, help="Date de la partition, AAAA-MM-JJ")
    parseur.add_argument("--schema", required=True, help="Schéma cible (principal ou volume)")
    arguments = parseur.parse_args()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    try:
        charger(arguments.run_date, arguments.schema)
    except (ErreurChargement, ErreurConnexion) as erreur:
        print(f"ERREUR : {erreur}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

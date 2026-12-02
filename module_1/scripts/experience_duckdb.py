"""Course PostgreSQL contre DuckDB sur la partition volume (module 1, chapitre 5).

Le MÊME texte SQL est exécuté dans les deux moteurs :
  - PostgreSQL : schéma volume ;
  - DuckDB     : vues sur les Parquet de la même partition.
Pour chaque requête : résultats comparés par empreinte (sha256 du résultat
trié, pas "à l'oeil"), puis temps médian (5 mesures, la première à froid ignorée).

Usage : PYTHONPATH=src python scripts/experience_duckdb.py
"""
import argparse
import hashlib
import statistics
import time
from decimal import Decimal

import duckdb

from senmarket_bases.connexions import connexion_postgres
from senmarket_bases.enrichissement import DOSSIER_PROCESSED

TABLES = ["clients", "produits", "commandes", "lignes_commande", "paiements"]

REQUETES = {
    "jointure + agrégation (CA par région)": """
        SELECT cl.region, sum(l.montant_xof) AS ca
        FROM lignes_commande l
        JOIN commandes c ON c.commande_id = l.commande_id
        JOIN clients cl ON cl.client_id = c.client_id
        GROUP BY cl.region ORDER BY cl.region""",
    "fenêtre (top 3 produits par catégorie)": """
        WITH v AS (
            SELECT p.categorie, p.produit_id, sum(l.quantite) AS q
            FROM lignes_commande l JOIN produits p ON p.produit_id = l.produit_id
            GROUP BY p.categorie, p.produit_id),
        r AS (
            SELECT *, row_number() OVER (PARTITION BY categorie ORDER BY q DESC, produit_id) AS rang
            FROM v)
        SELECT categorie, produit_id, q FROM r WHERE rang <= 3 ORDER BY categorie, rang""",
    "anti-jointure (commandes sans paiement réussi)": """
        SELECT count(*) AS nb FROM commandes c
        WHERE NOT EXISTS (
            SELECT 1 FROM paiements p
            WHERE p.commande_id = c.commande_id AND p.statut_paiement = 'reussi')""",
}


def _normaliser(valeur):
    """PostgreSQL renvoie des Decimal pour sum() ; DuckDB des entiers : on unifie."""
    return int(valeur) if isinstance(valeur, Decimal) else valeur


def _empreinte(lignes):
    """Empreinte du CONTENU, indépendante de l'ordre : PostgreSQL trie selon la langue
    (É avec E), DuckDB octet par octet (É après Z). On trie donc ici, en Python."""
    normalisees = [[_normaliser(v) for v in ligne] for ligne in lignes]
    texte = repr(sorted(normalisees, key=repr))
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()[:12]


def _mediane_ms(executer, repetitions=5):
    durees = []
    for _ in range(repetitions + 1):
        debut = time.perf_counter()
        executer()
        durees.append((time.perf_counter() - debut) * 1000)
    return statistics.median(durees[1:])  # la première mesure (à froid) est ignorée


def main():
    parseur = argparse.ArgumentParser(description="PostgreSQL contre DuckDB.")
    parseur.add_argument("--run-date", default="2026-11-02")
    parseur.add_argument("--schema", default="volume")
    arguments = parseur.parse_args()

    dossier = DOSSIER_PROCESSED / f"date={arguments.run_date}"
    duck = duckdb.connect()  # base en mémoire : rien n'est écrit sur disque
    for table in TABLES:
        duck.execute(
            f"CREATE VIEW {table} AS SELECT * FROM read_parquet('{dossier / (table + '.parquet')}')")

    pg = connexion_postgres()
    pg.execute(f"SET search_path TO {arguments.schema}")
    try:
        print(f"Partition {arguments.run_date} / schéma PostgreSQL {arguments.schema}\n")
        print(f"{'requête':<50}{'postgres ms':>12}{'duckdb ms':>11}{'rapport':>9}  résultat")
        for nom, requete in REQUETES.items():
            lignes_pg = pg.execute(requete).fetchall()
            lignes_duck = duck.execute(requete).fetchall()
            identique = _empreinte(lignes_pg) == _empreinte(lignes_duck)
            t_pg = _mediane_ms(lambda: pg.execute(requete).fetchall())
            t_duck = _mediane_ms(lambda: duck.execute(requete).fetchall())
            print(f"{nom:<50}{t_pg:>12.1f}{t_duck:>11.1f}{t_pg / t_duck:>8.1f}x  "
                  f"{'identique (' + _empreinte(lignes_duck) + ')' if identique else 'DIFFÉRENT !'}")
    finally:
        pg.close()
        duck.close()


if __name__ == "__main__":
    main()

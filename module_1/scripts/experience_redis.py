"""Expériences Redis (module 1, chapitre 4) : classement et cache.

1) Le top 10 des vues sur 7 jours calculé par Redis (rejeu du Parquet) doit
   être identique à celui calculé par SQL dans PostgreSQL.
2) Mesure du cache-aside : hit ratio et latences p50 / p95, avec et sans cache.

Toutes les clés commencent par "exp:" et sont supprimées à la fin.
Usage : PYTHONPATH=src python scripts/experience_redis.py
"""
import argparse
import random
import time
from datetime import date

from senmarket_bases.connexions import client_redis, connexion_postgres
from senmarket_bases.enrichissement import DOSSIER_PROCESSED
from senmarket_bases.redis_usages import (
    fiche_produit_sql, lire_avec_cache, rejouer_vues, top_produits_sql, top_sur_jours,
)

PREFIXE = "exp:"


def _top_sql(conn, schema, jours):
    """Même top 10 en SQL. Égalités : vues décroissantes, puis produit_id croissant."""
    lignes = conn.execute(
        f"SELECT produit_id, count(*) AS vues FROM {schema}.navigation "
        f"WHERE type_evenement = 'vue_produit' AND produit_id IS NOT NULL "
        f"AND (date_evenement AT TIME ZONE 'UTC')::date = ANY(%s) "
        f"GROUP BY produit_id ORDER BY vues DESC, produit_id ASC LIMIT 10",
        ([date.fromisoformat(j) for j in jours],)).fetchall()
    return [(produit, int(vues)) for produit, vues in lignes]


def _percentile(valeurs, p):
    triees = sorted(valeurs)
    return triees[min(len(triees) - 1, int(len(triees) * p))]


def _chronometrer(appels):
    """Exécute chaque appel, renvoie (durées en ms, origines renvoyées)."""
    durees, origines = [], []
    for appel in appels:
        debut = time.perf_counter()
        origines.append(appel())
        durees.append((time.perf_counter() - debut) * 1000)
    return durees, origines


def _vider_cache(r):
    for cle in r.scan_iter(match=f"{PREFIXE}cache:*"):
        r.delete(cle)


def _ligne(nom, sans, avec, origines):
    hit = origines.count("cache") / len(origines)
    print(f"{nom:<20}{_percentile(sans, 0.5):>9.2f}{_percentile(sans, 0.95):>9.2f}"
          f"{_percentile(avec, 0.5):>9.2f}{_percentile(avec, 0.95):>9.2f}{hit:>10.1%}")


def main():
    parseur = argparse.ArgumentParser(description="Expériences Redis.")
    parseur.add_argument("--run-date", default="2026-10-29", help="partition pour le classement")
    parseur.add_argument("--schema", default="principal", help="schéma PostgreSQL du classement")
    parseur.add_argument("--schema-cache", default="volume", help="schéma pour mesurer le cache")
    arguments = parseur.parse_args()

    r = client_redis()
    conn = connexion_postgres()
    try:
        # --- 1) Classement : Redis contre SQL ---
        fichier = DOSSIER_PROCESSED / f"date={arguments.run_date}" / "navigation.parquet"
        jours = rejouer_vues(r, fichier, prefixe=PREFIXE)[-7:]  # les 7 derniers jours des données
        top_redis = top_sur_jours(r, jours, n=10, prefixe=PREFIXE)
        top_pg = _top_sql(conn, arguments.schema, jours)
        print(f"Top 10 des vues, jours {jours[0]} à {jours[-1]} (égalités : id croissant)")
        for rang, ((p_r, v_r), (p_s, v_s)) in enumerate(zip(top_redis, top_pg), start=1):
            print(f"  {rang:>2}. Redis {p_r} ({v_r:>4})   SQL {p_s} ({v_s:>4})")
        print("Redis et SQL identiques :", top_redis == top_pg, "\n")

        # --- 2) Cache-aside : latences et hit ratio ---
        schema = arguments.schema_cache
        print(f"Cache-aside sur le schéma {schema} (latences en ms)")
        print(f"{'scénario':<20}{'sans p50':>9}{'sans p95':>9}{'avec p50':>9}{'avec p95':>9}{'hit ratio':>10}")

        # Scénario A : la page "top produits" (requête lourde), 200 affichages
        sans, _ = _chronometrer(
            [lambda: (top_produits_sql(conn, schema), "base")[1]] * 200)
        _vider_cache(r)
        avec, origines = _chronometrer(
            [lambda: lire_avec_cache(
                r, f"{PREFIXE}cache:top", lambda: top_produits_sql(conn, schema))[1]] * 200)
        _ligne("top produits (200)", sans, avec, origines)

        # Scénario B : fiches produit, 1000 demandes, quelques produits très demandés
        ids = [ligne[0] for ligne in conn.execute(
            f"SELECT produit_id FROM {schema}.produits ORDER BY produit_id")]
        rng = random.Random(42)  # graine fixe : mesure reproductible
        demandes = rng.choices(ids, weights=[1 / (i + 1) for i in range(len(ids))], k=1000)
        sans, _ = _chronometrer(
            [(lambda p=p: (fiche_produit_sql(conn, schema, p), "base")[1]) for p in demandes])
        _vider_cache(r)
        avec, origines = _chronometrer(
            [(lambda p=p: lire_avec_cache(
                r, f"{PREFIXE}cache:produit:{p}",
                lambda: fiche_produit_sql(conn, schema, p))[1]) for p in demandes])
        _ligne("fiche produit (1000)", sans, avec, origines)
    finally:
        for cle in r.scan_iter(match=f"{PREFIXE}*"):
            r.delete(cle)  # aucune trace de l'expérience
        conn.close()
        r.close()


if __name__ == "__main__":
    main()

"""Mesure : COPY contre une boucle d'INSERT sur 20 000 lignes.

Table temporaire (disparaît à la fin) : aucune donnée de SenMarket touchée.
Chaque méthode est mesurée 3 fois ; on garde la médiane.
Usage : PYTHONPATH=src python scripts/mesure_copy.py
"""
import statistics
import time

from senmarket_bases.connexions import connexion_postgres

NB_LIGNES = 20_000
REPETITIONS = 3


def avec_inserts(connexion):
    """Un INSERT par ligne : un aller-retour réseau à chaque fois."""
    for i in range(NB_LIGNES):
        connexion.execute("INSERT INTO mesure_copy (id, texte) VALUES (%s, %s)", (i, f"ligne {i}"))


def avec_copy(connexion):
    """Un seul flux COPY pour toutes les lignes."""
    with connexion.cursor() as curseur:
        with curseur.copy("COPY mesure_copy (id, texte) FROM STDIN") as copie:
            for i in range(NB_LIGNES):
                copie.write_row((i, f"ligne {i}"))


def mediane(connexion, methode):
    """Médiane des durées de la méthode, en secondes."""
    durees = []
    for _ in range(REPETITIONS):
        connexion.execute("TRUNCATE mesure_copy")
        debut = time.perf_counter()
        methode(connexion)
        connexion.commit()
        durees.append(time.perf_counter() - debut)
    return statistics.median(durees)


with connexion_postgres() as connexion:
    connexion.execute("CREATE TEMP TABLE mesure_copy (id INTEGER, texte TEXT)")
    t_insert = mediane(connexion, avec_inserts)
    t_copy = mediane(connexion, avec_copy)
print(f"{NB_LIGNES} lignes, médiane de {REPETITIONS} mesures")
print(f"  boucle d'INSERT : {t_insert:.2f} s")
print(f"  COPY            : {t_copy:.2f} s")
print(f"  COPY est {t_insert / t_copy:.0f} fois plus rapide")

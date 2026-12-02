"""Expérience : plantage entre la commande et le paiement (module 1, chapitre 2.4).

On simule 100 commandes qui plantent APRÈS l'insertion de la commande et
AVANT celle du paiement, d'abord sans transaction, puis avec une transaction.
On compte les commandes orphelines (sans paiement).

Usage : PYTHONPATH=src python scripts/experience_atomicite.py --schema principal
"""
import argparse
import re

from senmarket_bases.connexions import connexion_postgres

NB_ESSAIS = 100


def _passer_commande_qui_plante(conn, client, identifiant):
    """Insère la commande, puis plante avant d'écrire le paiement."""
    conn.execute(
        "INSERT INTO commandes (commande_id, client_id, date_commande, statut) "
        "VALUES (%s, %s, CURRENT_DATE, 'en_cours')", (identifiant, client))
    raise RuntimeError("panne simulée entre la commande et le paiement")
    # Le paiement qui devrait suivre n'est jamais atteint.


def _orphelines(conn):
    """Compte les commandes de l'expérience qui n'ont aucun paiement."""
    return conn.execute(
        "SELECT count(*) FROM commandes c WHERE c.commande_id LIKE 'ATO-%' "
        "AND NOT EXISTS (SELECT 1 FROM paiements p WHERE p.commande_id = c.commande_id)"
    ).fetchone()[0]


def _nettoyer(conn):
    """Supprime les commandes de l'expérience."""
    conn.execute("DELETE FROM commandes WHERE commande_id LIKE 'ATO-%'")


def main():
    parseur = argparse.ArgumentParser(description="Expérience d'atomicité.")
    parseur.add_argument("--schema", required=True)
    arguments = parseur.parse_args()
    if not re.fullmatch(r"[a-z_][a-z0-9_]*", arguments.schema):
        raise SystemExit("Nom de schéma invalide.")

    conn = connexion_postgres()
    conn.autocommit = True  # chaque ordre est validé tout de suite, sauf dans un bloc transaction
    conn.execute(f"SET search_path TO {arguments.schema}")
    client = conn.execute("SELECT client_id FROM clients ORDER BY client_id LIMIT 1").fetchone()[0]

    try:
        _nettoyer(conn)
        print(f"{NB_ESSAIS} commandes qui plantent entre la commande et le paiement\n")
        print(f"{'variante':<22}{'commandes orphelines':>22}")

        # Variante 1 : sans transaction. La commande est déjà validée quand ça plante.
        for i in range(NB_ESSAIS):
            try:
                _passer_commande_qui_plante(conn, client, f"ATO-SANS-{i}")
            except RuntimeError:
                pass
        print(f"{'sans transaction':<22}{_orphelines(conn):>22}")
        _nettoyer(conn)

        # Variante 2 : avec transaction. Le plantage annule la commande aussi.
        for i in range(NB_ESSAIS):
            try:
                with conn.transaction():
                    _passer_commande_qui_plante(conn, client, f"ATO-AVEC-{i}")
            except RuntimeError:
                pass
        print(f"{'avec transaction':<22}{_orphelines(conn):>22}")
    finally:
        _nettoyer(conn)  # aucune trace de l'expérience, quoi qu'il arrive
        conn.close()


if __name__ == "__main__":
    main()

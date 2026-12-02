"""Expérience : deux acheteurs, un seul article (module 1, chapitre 2.4).

Quatre variantes d'une commande, 200 essais chacune. Deux threads (chacun
avec SA connexion) achètent le même produit flash, remis à stock = 1 avant
chaque essai. On compte les doubles ventes.

Usage : PYTHONPATH=src python scripts/experience_double_vente.py --schema principal
"""
import argparse
import re
import threading
import time

import psycopg

from senmarket_bases.connexions import connexion_postgres

NB_ESSAIS = 200
PAUSE = 0.01  # courte pause entre la lecture et l'écriture : élargit la fenêtre de course


def _creer_commande(conn, client, produit, identifiant):
    """Insère la commande, sa ligne et son paiement (le prix est symbolique)."""
    conn.execute(
        "INSERT INTO commandes (commande_id, client_id, date_commande, statut) "
        "VALUES (%s, %s, CURRENT_DATE, 'en_cours')", (f"EXP-{identifiant}", client))
    conn.execute(
        "INSERT INTO lignes_commande (ligne_commande_id, commande_id, produit_id, "
        "quantite, prix_unitaire_xof, montant_xof) VALUES (%s, %s, %s, 1, 1000, 1000)",
        (f"LEX-{identifiant}", f"EXP-{identifiant}", produit))
    conn.execute(
        "INSERT INTO paiements (paiement_id, commande_id, methode_paiement, "
        "statut_paiement, montant_xof, date_paiement) "
        "VALUES (%s, %s, 'especes', 'reussi', 1000, CURRENT_DATE)",
        (f"PEX-{identifiant}", f"EXP-{identifiant}"))


def acheter_naif(conn, client, produit, identifiant):
    """Lire le stock, vérifier, écrire : deux temps, sans transaction (autocommit)."""
    stock = conn.execute("SELECT stock FROM produits WHERE produit_id = %s", (produit,)).fetchone()[0]
    if stock < 1:
        return False
    time.sleep(PAUSE)
    conn.execute("UPDATE produits SET stock = %s WHERE produit_id = %s", (stock - 1, produit))
    _creer_commande(conn, client, produit, identifiant)
    return True


def acheter_transaction_seule(conn, client, produit, identifiant):
    """Même logique en deux temps, mais dans UNE transaction (atomicité sans isolation)."""
    with conn.transaction():
        return acheter_naif(conn, client, produit, identifiant)


def acheter_atomique(conn, client, produit, identifiant):
    """Mise à jour conditionnelle : la base décrémente seulement s'il reste du stock."""
    with conn.transaction():
        touchees = conn.execute(
            "UPDATE produits SET stock = stock - 1 WHERE produit_id = %s AND stock >= 1",
            (produit,)).rowcount
        if touchees == 0:
            return False  # plus de stock : refus propre
        _creer_commande(conn, client, produit, identifiant)
        return True


def acheter_verrou(conn, client, produit, identifiant):
    """SELECT ... FOR UPDATE : le second acheteur attend que le premier ait fini."""
    with conn.transaction():
        stock = conn.execute(
            "SELECT stock FROM produits WHERE produit_id = %s FOR UPDATE", (produit,)).fetchone()[0]
        if stock < 1:
            return False
        time.sleep(PAUSE)
        conn.execute("UPDATE produits SET stock = stock - 1 WHERE produit_id = %s", (produit,))
        _creer_commande(conn, client, produit, identifiant)
        return True


VARIANTES = {
    "naif (autocommit)": acheter_naif,
    "transaction seule": acheter_transaction_seule,
    "update atomique": acheter_atomique,
    "select for update": acheter_verrou,
}


def _acheteur(fonction, schema, client, produit, identifiant, barriere, resultats):
    """Un acheteur : sa propre connexion, départ synchronisé par la barrière."""
    conn = connexion_postgres()
    conn.autocommit = True
    conn.execute(f"SET search_path TO {schema}")
    try:
        barriere.wait()  # les deux acheteurs partent exactement en même temps
        resultats.append(fonction(conn, client, produit, identifiant))
    except psycopg.Error as exc:
        resultats.append(False)
        print("  erreur SQL :", str(exc).splitlines()[0])
    finally:
        conn.close()


def _nettoyer(admin):
    """Supprime les lignes de l'expérience (ordre : enfants d'abord)."""
    admin.execute("DELETE FROM paiements WHERE paiement_id LIKE 'PEX-%'")
    admin.execute("DELETE FROM lignes_commande WHERE ligne_commande_id LIKE 'LEX-%'")
    admin.execute("DELETE FROM commandes WHERE commande_id LIKE 'EXP-%'")


def main():
    parseur = argparse.ArgumentParser(description="Expérience de la double vente.")
    parseur.add_argument("--schema", required=True)
    arguments = parseur.parse_args()
    if not re.fullmatch(r"[a-z_][a-z0-9_]*", arguments.schema):
        raise SystemExit("Nom de schéma invalide.")
    schema = arguments.schema

    admin = connexion_postgres()
    admin.autocommit = True
    admin.execute(f"SET search_path TO {schema}")
    ligne = admin.execute(
        "SELECT produit_id, stock FROM produits WHERE stock BETWEEN 1 AND 5 "
        "ORDER BY produit_id LIMIT 1").fetchone()
    if ligne is None:
        raise SystemExit("Aucun produit flash (stock 1 à 5) : recharge la partition.")
    produit, stock_initial = ligne
    client = admin.execute("SELECT client_id FROM clients ORDER BY client_id LIMIT 1").fetchone()[0]
    print(f"Produit flash : {produit} (stock initial {stock_initial}, remis à 1 avant chaque essai)")
    print(f"{NB_ESSAIS} essais par variante, 2 acheteurs simultanés\n")
    print(f"{'variante':<22}{'doubles ventes':>16}{'ventes en trop':>16}{'temps (s)':>12}")

    try:
        for nom, fonction in VARIANTES.items():
            _nettoyer(admin)
            doubles = en_trop = 0
            debut = time.perf_counter()
            for essai in range(NB_ESSAIS):
                admin.execute("UPDATE produits SET stock = 1 WHERE produit_id = %s", (produit,))
                barriere = threading.Barrier(2)
                resultats = []
                fils = [
                    threading.Thread(target=_acheteur, args=(
                        fonction, schema, client, produit,
                        f"{nom[:3]}-{essai}-{k}", barriere, resultats))
                    for k in range(2)
                ]
                for fil in fils:
                    fil.start()
                for fil in fils:
                    fil.join()
                ventes = sum(1 for r in resultats if r)
                doubles += ventes == 2
                en_trop += max(0, ventes - 1)
            duree = time.perf_counter() - debut
            print(f"{nom:<22}{doubles:>16}{en_trop:>16}{duree:>12.1f}")
            _nettoyer(admin)
    finally:
        # On remet le produit dans son état d'origine, quoi qu'il arrive.
        admin.execute("UPDATE produits SET stock = %s WHERE produit_id = %s", (stock_initial, produit))
        _nettoyer(admin)
        admin.close()


if __name__ == "__main__":
    main()

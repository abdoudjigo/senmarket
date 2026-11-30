"""Tests du générateur : la « vérité » est cohérente, la génération est reproductible."""
import numpy as np
import pandas as pd
import pytest

from module_0 import generateur

RUN_DATE = "2026-10-29"


def fabriquer(seed=42):
    rng = np.random.default_rng([seed, int(RUN_DATE.replace("-", ""))])
    return generateur.generer_verite(RUN_DATE, 500, 365, rng)


def test_cles_primaires_uniques():
    cles = {"clients": "client_id", "produits": "produit_id", "commandes": "commande_id",
            "lignes_commande": "ligne_commande_id", "paiements": "paiement_id", "avis": "avis_id"}
    t = fabriquer()
    for table, cle in cles.items():
        assert t[table][cle].is_unique, table


def test_aucune_cle_etrangere_orpheline():
    t = fabriquer()
    assert t["commandes"]["client_id"].isin(t["clients"]["client_id"]).all()
    assert t["lignes_commande"]["commande_id"].isin(t["commandes"]["commande_id"]).all()
    assert t["lignes_commande"]["produit_id"].isin(t["produits"]["produit_id"]).all()
    assert t["paiements"]["commande_id"].isin(t["commandes"]["commande_id"]).all()


def test_montant_egal_quantite_fois_prix():
    lg = fabriquer()["lignes_commande"]
    assert (lg["montant_xof"] == lg["quantite"] * lg["prix_unitaire_xof"]).all()


def test_aucune_commande_dans_le_futur():
    # Les dates sont au format AAAA-MM-JJ : la comparaison de texte suit l'ordre chronologique
    assert (fabriquer()["commandes"]["date_commande"] <= RUN_DATE).all()


def test_un_avis_pointe_vers_un_produit_de_sa_commande():
    t = fabriquer()
    paires_commande = set(zip(t["lignes_commande"]["commande_id"], t["lignes_commande"]["produit_id"]))
    paires_avis = set(zip(t["avis"]["commande_id"], t["avis"]["produit_id"]))
    assert paires_avis <= paires_commande


def test_reproductible_meme_graine_memes_donnees():
    a, b = fabriquer(42), fabriquer(42)
    for nom in a:
        pd.testing.assert_frame_equal(a[nom], b[nom])


def test_graine_differente_donnees_differentes():
    assert not fabriquer(1)["lignes_commande"].equals(fabriquer(2)["lignes_commande"])


def test_erreur_defaut_inconnu():
    # Test d'erreur : un nom de défaut inconnu est refusé avant d'écrire quoi que ce soit
    with pytest.raises(SystemExit, match="inconnus"):
        generateur.main(["--run-date", RUN_DATE, "--defauts", "bidon"])

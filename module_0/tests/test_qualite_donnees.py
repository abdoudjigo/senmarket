"""Tests de qualité sur les VRAIES partitions déjà produites dans data/processed.
S'il n'existe aucune partition, ces tests sont ignorés (pas en échec)."""
import pandas as pd
import pytest

from module_0 import chemins

CLES = {"clients": "client_id", "vendeurs": "vendeur_id", "produits": "produit_id",
        "commandes": "commande_id", "lignes_commande": "ligne_commande_id",
        "paiements": "paiement_id", "avis": "avis_id", "navigation": "evenement_id"}

# (table enfant, colonne, table parente)
RELATIONS = [("produits", "vendeur_id", "vendeurs"), ("commandes", "client_id", "clients"),
             ("lignes_commande", "commande_id", "commandes"), ("lignes_commande", "produit_id", "produits"),
             ("paiements", "commande_id", "commandes"), ("avis", "client_id", "clients"),
             ("avis", "produit_id", "produits"), ("avis", "commande_id", "commandes")]

PARTITIONS = sorted(p.name.replace("date=", "") for p in chemins.DATA.glob("processed/date=*"))


@pytest.fixture
def tables(request):
    dossier = chemins.processed(request.param)
    return {nom: pd.read_parquet(dossier / f"{nom}.parquet") for nom in CLES}


@pytest.mark.parametrize("tables", PARTITIONS, indirect=True)
def test_cles_primaires_uniques(tables):
    for nom, cle in CLES.items():
        assert tables[nom][cle].is_unique, nom


@pytest.mark.parametrize("tables", PARTITIONS, indirect=True)
def test_zero_cle_etrangere_orpheline(tables):
    for enfant, colonne, parent in RELATIONS:
        ok = tables[enfant][colonne].isin(tables[parent][CLES[parent]])
        assert ok.all(), f"{enfant}.{colonne} -> {parent} : {(~ok).sum()} orphelin(s)"


@pytest.mark.parametrize("run_date", PARTITIONS)
def test_bilan_brut_egal_accepte_plus_rejete(run_date):
    bilan = pd.read_csv(chemins.rejected(run_date) / "bilan_nettoyage.csv")
    assert (bilan["brut"] == bilan["accepte"] + bilan["rejete"]).all()


@pytest.mark.parametrize("run_date", PARTITIONS)
def test_chaque_rejet_a_un_motif(run_date):
    for f in chemins.rejected(run_date).glob("*_rejetes.csv"):
        rej = pd.read_csv(f)
        if len(rej):
            assert rej["raison_rejet"].notna().all(), f.name

"""Tests de l'enrichissement : reproductibilité et invariants métier.

Ces tests utilisent la partition 2026-10-29 du module 0 (data/processed).
La sortie est écrite dans un dossier temporaire, jamais dans bases_enriched/.
"""
import hashlib
import json

import pandas as pd
import pytest

from senmarket_bases.enrichissement import (
    COMMENTAIRES,
    DOSSIER_PROCESSED,
    ErreurEnrichissement,
    enrichir,
)

DATE = "2026-10-29"
FICHIERS = ["stock.csv", "catalogue.jsonl", "avis_commentaires.csv", "paiements_references.csv"]


def _empreinte(chemin):
    """Empreinte sha256 d'un fichier."""
    return hashlib.sha256(chemin.read_bytes()).hexdigest()


def _lire_parquet(nom):
    return pd.read_parquet(DOSSIER_PROCESSED / f"date={DATE}" / f"{nom}.parquet")


@pytest.fixture(scope="module")
def sortie(tmp_path_factory):
    """Lance l'enrichissement une fois et renvoie le dossier de sortie."""
    if not (DOSSIER_PROCESSED / f"date={DATE}").is_dir():
        pytest.skip(f"partition {DATE} absente de data/processed")
    base = tmp_path_factory.mktemp("enrichi")
    return enrichir(DATE, dossier_sortie=base)


def test_reproductible(sortie, tmp_path):
    """Relancer le script donne exactement les mêmes fichiers."""
    second = enrichir(DATE, dossier_sortie=tmp_path)
    for nom in FICHIERS:
        assert _empreinte(sortie / nom) == _empreinte(second / nom), nom


def test_catalogue_correspond_aux_produits(sortie):
    """Chaque produit_id du catalogue existe dans produits, et inversement."""
    produits = set(_lire_parquet("produits")["produit_id"])
    lignes = (sortie / "catalogue.jsonl").read_text(encoding="utf-8").splitlines()
    ids = [json.loads(ligne)["produit_id"] for ligne in lignes]
    assert set(ids) == produits
    assert len(ids) == len(set(ids))


def test_stock_valide(sortie):
    """Aucun stock négatif, des ruptures, au moins trois produits flash."""
    stock = pd.read_csv(sortie / "stock.csv")
    assert (stock["stock"] >= 0).all()
    assert (stock["stock"] == 0).sum() >= 1
    assert stock["stock"].between(1, 5).sum() >= 3
    assert stock["produit_id"].is_unique


def test_catalogue_formes_variables(sortie):
    """Au moins trois jeux d'attributs, dont un objet imbriqué et une liste."""
    lignes = (sortie / "catalogue.jsonl").read_text(encoding="utf-8").splitlines()
    attributs = [json.loads(ligne)["attributs"] for ligne in lignes]
    formes = {tuple(sorted(a)) for a in attributs}
    assert len(formes) >= 3
    valeurs = [v for a in attributs for v in a.values()]
    assert any(isinstance(v, dict) for v in valeurs)
    assert any(isinstance(v, list) for v in valeurs)


def test_un_commentaire_par_avis_et_coherent(sortie):
    """Un commentaire par avis, du bon registre selon la note."""
    avis = _lire_parquet("avis")
    comm = pd.read_csv(sortie / "avis_commentaires.csv")
    fusion = avis[["avis_id", "note"]].merge(comm, on="avis_id")
    assert len(comm) == len(avis) and len(fusion) == len(avis)
    assert fusion["commentaire"].notna().all()
    bas = fusion[fusion["note"] <= 2]["commentaire"]
    haut = fusion[fusion["note"] >= 4]["commentaire"]
    assert bas.isin(COMMENTAIRES["negatif"]).all()
    assert haut.isin(COMMENTAIRES["positif"]).all()


def test_references_uniques(sortie):
    """Références uniques, vides pour les espèces seulement."""
    paiements = _lire_parquet("paiements")[["paiement_id", "methode_paiement"]]
    refs = pd.read_csv(sortie / "paiements_references.csv", dtype=str, keep_default_na=False)
    fusion = refs.merge(paiements, on="paiement_id")
    assert len(fusion) == len(paiements)
    especes = fusion["methode_paiement"] == "especes"
    assert (fusion.loc[especes, "reference_transaction"] == "").all()
    electroniques = fusion.loc[~especes, "reference_transaction"]
    assert (electroniques != "").all()
    assert electroniques.is_unique


def test_partition_inexistante(tmp_path):
    """Une partition absente donne un message qui liste les partitions existantes."""
    (tmp_path / "date=2026-01-01").mkdir()
    with pytest.raises(ErreurEnrichissement, match="2026-01-01"):
        enrichir("2099-12-31", dossier_processed=tmp_path, dossier_sortie=tmp_path / "out")
    assert not (tmp_path / "out").exists()  # rien n'a été créé à moitié

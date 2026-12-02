"""Tests du chargeur PostgreSQL : fidélité, idempotence, atomicité, erreurs.

Nécessite PostgreSQL healthy et la partition 2026-10-29 du module 0.
Tout se passe dans un schéma jetable (test_chargement), supprimé à la fin.
"""
from pathlib import Path

import pandas as pd
import pytest

from senmarket_bases import charger_postgres
from senmarket_bases.charger_postgres import ORDRE, ErreurChargement, charger
from senmarket_bases.connexions import connexion_postgres
from senmarket_bases.enrichissement import DOSSIER_PROCESSED, enrichir

DATE = "2026-10-29"
SCHEMA = "test_chargement"
DDL = Path(__file__).resolve().parents[1] / "sql" / "01_schema.sql"


@pytest.fixture(scope="module")
def enrichi(tmp_path_factory):
    """Crée le schéma de test et les fichiers d'enrichissement ; nettoie à la fin."""
    if not (DOSSIER_PROCESSED / f"date={DATE}").is_dir():
        pytest.skip(f"partition {DATE} absente de data/processed")
    dossier = tmp_path_factory.mktemp("enrichi")
    enrichir(DATE, dossier_sortie=dossier)
    # Le fichier SQL utilise la variable psql :schema ; on la remplace par le schéma de test.
    ddl = DDL.read_text(encoding="utf-8").replace(":schema", SCHEMA)
    with connexion_postgres() as connexion:
        connexion.execute(ddl)
    yield dossier
    with connexion_postgres() as connexion:
        connexion.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")


def _etat():
    """Photographie de la base : lignes par table, somme des stocks et des montants."""
    with connexion_postgres() as connexion:
        comptes = {
            nom: connexion.execute(f"SELECT count(*) FROM {SCHEMA}.{nom}").fetchone()[0]
            for nom in ORDRE
        }
        stock = connexion.execute(f"SELECT sum(stock) FROM {SCHEMA}.produits").fetchone()[0]
        paye = connexion.execute(f"SELECT sum(montant_xof) FROM {SCHEMA}.paiements").fetchone()[0]
    return comptes, stock, paye


def test_comptes_et_sommes_identiques_au_parquet(enrichi):
    """Chaque table a autant de lignes que le Parquet, et les sommes concordent."""
    charger(DATE, SCHEMA, dossier_enrichi=enrichi)
    comptes, _, _ = _etat()
    for nom in ORDRE:
        parquet = pd.read_parquet(DOSSIER_PROCESSED / f"date={DATE}" / f"{nom}.parquet")
        assert comptes[nom] == len(parquet), nom
    lignes = pd.read_parquet(DOSSIER_PROCESSED / f"date={DATE}" / "lignes_commande.parquet")
    with connexion_postgres() as connexion:
        somme = connexion.execute(
            f"SELECT sum(montant_xof) FROM {SCHEMA}.lignes_commande").fetchone()[0]
    assert somme == int(lignes["montant_xof"].sum())


def test_especes_sans_reference_en_null(enrichi):
    """Les espèces ont une référence NULL (pas un texte vide)."""
    charger(DATE, SCHEMA, dossier_enrichi=enrichi)
    with connexion_postgres() as connexion:
        ligne = connexion.execute(
            f"SELECT count(*), count(reference_transaction) FROM {SCHEMA}.paiements "
            "WHERE methode_paiement = 'especes'").fetchone()
    assert ligne[0] > 0 and ligne[1] == 0


def test_double_execution_sans_changement(enrichi):
    """Relancer le chargeur laisse la base strictement identique (idempotence)."""
    charger(DATE, SCHEMA, dossier_enrichi=enrichi)
    avant = _etat()
    charger(DATE, SCHEMA, dossier_enrichi=enrichi)
    assert _etat() == avant


def test_atomicite_echec_au_milieu(enrichi, monkeypatch):
    """Un plantage pendant 'paiements' ne laisse aucune trace : l'ancien état revient."""
    charger(DATE, SCHEMA, dossier_enrichi=enrichi)
    avant = _etat()
    original = charger_postgres._copier_table

    def avec_panne(curseur, schema, nom, df):
        if nom == "paiements":
            raise RuntimeError("panne simulée")
        return original(curseur, schema, nom, df)

    monkeypatch.setattr(charger_postgres, "_copier_table", avec_panne)
    with pytest.raises(RuntimeError, match="panne simulée"):
        charger(DATE, SCHEMA, dossier_enrichi=enrichi)
    assert _etat() == avant  # le TRUNCATE a été annulé, rien n'est à moitié chargé


def test_partition_inexistante(enrichi):
    """Une partition absente : message qui liste les partitions disponibles."""
    with pytest.raises(ErreurChargement, match=DATE):
        charger("2099-12-31", SCHEMA, dossier_enrichi=enrichi)


def test_schema_absent(enrichi):
    """Un schéma inexistant : message qui indique quoi faire."""
    with pytest.raises(ErreurChargement, match="01_schema.sql"):
        charger(DATE, "schema_inexistant", dossier_enrichi=enrichi)


def test_nom_de_schema_invalide(enrichi):
    """Un nom de schéma suspect est refusé avant tout accès à la base."""
    with pytest.raises(ErreurChargement, match="invalide"):
        charger(DATE, "x; DROP TABLE clients", dossier_enrichi=enrichi)

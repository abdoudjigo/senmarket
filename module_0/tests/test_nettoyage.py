"""Tests des règles de nettoyage, sur de tout petits jeux de données écrits à la main."""
import pandas as pd
import pytest

from module_0 import chemins, nettoyage


@pytest.mark.parametrize("texte", ["45 000 FCFA", "45000 F CFA", "45.000 XOF", "45000"])
def test_clean_montant_formats_lisibles(texte):
    # Quel que soit le format écrit, on retrouve 45000 avec certitude : on corrige
    assert nettoyage.clean_montant(pd.Series([texte])).iloc[0] == 45000


def test_clean_montant_illisible():
    # Un texte sans aucun chiffre ne peut pas être corrigé : valeur absente
    assert pd.isna(nettoyage.clean_montant(pd.Series(["abc"])).iloc[0])


def test_copie_exacte_garde_la_premiere():
    brut = pd.DataFrame({"id": ["A", "A", "B"], "x": ["1", "1", "2"]})
    motifs = pd.Series("", index=brut.index, dtype=object)
    nettoyage.controler_cle(brut, "id", motifs)
    assert motifs.tolist() == ["", "doublon_exact", ""]


def test_meme_cle_contenu_different_rejette_toutes_les_occurrences():
    brut = pd.DataFrame({"id": ["A", "A"], "x": ["1", "2"]})
    motifs = pd.Series("", index=brut.index, dtype=object)
    nettoyage.controler_cle(brut, "id", motifs)
    assert motifs.tolist() == ["cle_primaire_conflit", "cle_primaire_conflit"]


def test_montant_manquant_est_recalcule():
    # Montant absent : on le retrouve avec quantité x prix, la ligne est gardée
    brut = pd.DataFrame({"ligne_commande_id": ["LIG1"], "commande_id": ["CMD1"], "produit_id": ["PRD1"],
                         "quantite": ["3"], "prix_unitaire_xof": ["1000"], "montant_xof": [None]})
    propres, rejetes = nettoyage.nettoyer_lignes(brut, pd.Series(["CMD1"]), pd.Series(["PRD1"]))
    assert len(rejetes) == 0
    assert propres["montant_xof"].iloc[0] == 3000


def test_prix_aberrant_est_rejete_avec_son_motif():
    brut = pd.DataFrame({"ligne_commande_id": ["LIG1"], "commande_id": ["CMD1"], "produit_id": ["PRD1"],
                         "quantite": ["1"], "prix_unitaire_xof": ["99999999"], "montant_xof": ["99999999"]})
    propres, rejetes = nettoyage.nettoyer_lignes(brut, pd.Series(["CMD1"]), pd.Series(["PRD1"]))
    assert len(propres) == 0
    assert "prix_unitaire_outlier" in rejetes["raison_rejet"].iloc[0]


def test_cascade_commande_rejetee_entraine_ses_lignes():
    # CMD2 a une date future : rejetée. Sa ligne LIG2 doit l'être aussi, sinon elle serait orpheline.
    commandes = pd.DataFrame({"commande_id": ["CMD1", "CMD2"], "client_id": ["CLI1", "CLI1"],
                              "date_commande": ["2026-10-01", "2027-01-01"], "statut": ["livree", "livree"]})
    cmd_ok, cmd_ko = nettoyage.nettoyer_commandes(commandes, pd.Series(["CLI1"]), "2026-10-29")
    assert cmd_ok["commande_id"].tolist() == ["CMD1"]
    assert cmd_ko["raison_rejet"].iloc[0] == "date_future:date_commande"

    lignes = pd.DataFrame({"ligne_commande_id": ["LIG1", "LIG2"], "commande_id": ["CMD1", "CMD2"],
                           "produit_id": ["PRD1", "PRD1"], "quantite": ["1", "1"],
                           "prix_unitaire_xof": ["1000", "1000"], "montant_xof": ["1000", "1000"]})
    lig_ok, lig_ko = nettoyage.nettoyer_lignes(lignes, cmd_ok["commande_id"], pd.Series(["PRD1"]))
    assert lig_ok["ligne_commande_id"].tolist() == ["LIG1"]
    assert lig_ko["raison_rejet"].iloc[0] == "cle_etrangere_invalide:commande_id"


def test_erreur_partition_inexistante():
    # Test d'erreur : message clair qui liste les partitions disponibles
    with pytest.raises(SystemExit, match="introuvable"):
        nettoyage.lire_raw("1999-01-01")


def test_erreur_colonne_obligatoire_absente(tmp_path, monkeypatch):
    # On redirige les données vers un dossier temporaire : on ne touche pas aux vraies données
    monkeypatch.setattr(chemins, "DATA", tmp_path)
    dossier = tmp_path / "raw" / "date=2026-01-01"
    dossier.mkdir(parents=True)
    colonnes = [c for c in nettoyage.COLONNES["clients"] if c != "ville"]
    pd.DataFrame(columns=colonnes).to_csv(dossier / "clients.csv", index=False)
    with pytest.raises(SystemExit, match="ville"):
        nettoyage.lire_raw("2026-01-01")

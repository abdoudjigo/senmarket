"""Tests des usages Redis : panier, expiration, classement, cache, panne.

Toutes les clés de test commencent par "test:" et sont nettoyées avant/après.
Nécessite Redis healthy.
"""
import time

import pandas as pd
import pytest
import redis

from senmarket_bases.connexions import client_redis
from senmarket_bases.redis_usages import (
    ajouter_au_panier, changer_quantite, lire_avec_cache, lire_panier,
    rejouer_vues, retirer_du_panier, top_sur_jours, vider_panier,
)

PREFIXE = "test:"


def _nettoyer(client):
    for cle in client.scan_iter(match=f"{PREFIXE}*"):
        client.delete(cle)


@pytest.fixture
def r():
    client = client_redis()
    _nettoyer(client)
    yield client
    _nettoyer(client)
    client.close()


def test_panier_cumule_modifie_et_vide(r):
    """Les ajouts s'additionnent ; on peut modifier, retirer et vider."""
    ajouter_au_panier(r, "C1", "P1", 2, prefixe=PREFIXE)
    ajouter_au_panier(r, "C1", "P1", 3, prefixe=PREFIXE)
    ajouter_au_panier(r, "C1", "P2", 1, prefixe=PREFIXE)
    assert lire_panier(r, "C1", prefixe=PREFIXE) == {"P1": 5, "P2": 1}
    changer_quantite(r, "C1", "P1", 1, prefixe=PREFIXE)
    retirer_du_panier(r, "C1", "P2", prefixe=PREFIXE)
    assert lire_panier(r, "C1", prefixe=PREFIXE) == {"P1": 1}
    vider_panier(r, "C1", prefixe=PREFIXE)
    assert lire_panier(r, "C1", prefixe=PREFIXE) == {}


def test_panier_quantite_invalide(r):
    """Test d'erreur : une quantité négative est refusée avec un message clair."""
    with pytest.raises(ValueError, match="positive"):
        ajouter_au_panier(r, "C1", "P1", -1, prefixe=PREFIXE)


def test_panier_abandonne_expire_seul(r):
    """Avec un TTL court, le panier disparaît tout seul."""
    ajouter_au_panier(r, "C2", "P1", 1, prefixe=PREFIXE, ttl=1)
    assert lire_panier(r, "C2", prefixe=PREFIXE) == {"P1": 1}
    time.sleep(1.5)
    assert lire_panier(r, "C2", prefixe=PREFIXE) == {}


def test_classement_egalites_et_idempotence(r, tmp_path):
    """Top 3 sur deux jours ; égalité départagée par produit_id ; rejouer ne double rien."""
    evenements = [
        ("vue_produit", "P2", "2026-01-01 10:00:00"), ("vue_produit", "P2", "2026-01-01 10:05:00"),
        ("vue_produit", "P1", "2026-01-01 11:00:00"), ("vue_produit", "P1", "2026-01-01 11:05:00"),
        ("vue_produit", "P3", "2026-01-01 12:00:00"),
        ("vue_produit", "P3", "2026-01-02 09:00:00"), ("vue_produit", "P3", "2026-01-02 09:05:00"),
        ("ajout_panier", "P1", "2026-01-01 11:30:00"),   # pas une vue : ignoré
        ("vue_produit", None, "2026-01-01 11:40:00"),    # sans produit : ignoré
    ]
    fichier = tmp_path / "navigation.parquet"
    pd.DataFrame(evenements, columns=["type_evenement", "produit_id", "date_evenement"]).to_parquet(fichier)

    jours = rejouer_vues(r, fichier, prefixe=PREFIXE)
    attendu = [("P3", 3), ("P1", 2), ("P2", 2)]  # P1 avant P2 : même score, id croissant
    assert jours == ["2026-01-01", "2026-01-02"]
    assert top_sur_jours(r, jours, n=3, prefixe=PREFIXE) == attendu

    rejouer_vues(r, fichier, prefixe=PREFIXE)  # rejeu : mêmes scores
    assert top_sur_jours(r, jours, n=3, prefixe=PREFIXE) == attendu


def test_cache_aside_premier_appel_base_second_cache(r):
    """Le premier appel va chercher en base, le second est servi par le cache avec un TTL."""
    appels = []

    def chargeur():
        appels.append(1)
        return {"valeur": 42}

    assert lire_avec_cache(r, f"{PREFIXE}cle", chargeur) == ({"valeur": 42}, "base")
    assert lire_avec_cache(r, f"{PREFIXE}cle", chargeur) == ({"valeur": 42}, "cache")
    assert len(appels) == 1
    assert 0 < r.ttl(f"{PREFIXE}cle") <= 60


def test_cache_indisponible_l_application_continue():
    """Test d'erreur : Redis injoignable, la valeur vient quand même de la base."""
    panne = redis.Redis(host="localhost", port=6399, socket_connect_timeout=1)
    valeur, origine = lire_avec_cache(panne, "test:cle", lambda: {"ok": 1})
    assert valeur == {"ok": 1}
    assert origine == "base (cache indisponible)"

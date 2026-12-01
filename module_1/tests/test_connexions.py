"""Tests des connexions : réussite, mauvais mot de passe, variable absente.

Ces tests exigent que les trois conteneurs soient healthy (dc ps).
"""
import pytest

from senmarket_bases.connexions import (
    ErreurConnexion,
    client_mongo,
    client_redis,
    connexion_postgres,
)


def test_postgres_repond():
    """PostgreSQL répond à une requête simple."""
    with connexion_postgres() as conn:
        assert conn.execute("SELECT 1").fetchone()[0] == 1


def test_mongo_repond():
    """MongoDB répond au ping."""
    client = client_mongo()
    try:
        assert client.admin.command("ping")["ok"] == 1
    finally:
        client.close()


def test_redis_repond():
    """Redis répond au PING."""
    client = client_redis()
    try:
        assert client.ping() is True
    finally:
        client.close()


@pytest.mark.parametrize(
    "fabrique, service",
    [
        (connexion_postgres, "PostgreSQL"),
        (client_mongo, "MongoDB"),
        (client_redis, "Redis"),
    ],
)
def test_mauvais_mot_de_passe(fabrique, service):
    """Un mauvais mot de passe donne un message clair, sans fuite du secret."""
    with pytest.raises(ErreurConnexion) as erreur:
        fabrique(mot_de_passe="mauvais")
    message = str(erreur.value)
    assert service in message
    assert "mauvais" not in message


def test_variable_absente(monkeypatch):
    """Une variable manquante est signalée par son nom."""
    monkeypatch.delenv("POSTGRES_PASSWORD")
    with pytest.raises(ErreurConnexion, match="POSTGRES_PASSWORD"):
        connexion_postgres()

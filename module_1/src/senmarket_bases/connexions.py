"""Connexions aux trois bases de SenMarket (module 1).

Ce fichier est le SEUL endroit qui lit le fichier .env. Tous les autres
modules demandent leur connexion ici et ne voient jamais un mot de passe.

Chaque fonction :
  1. lit sa configuration dans les variables d'environnement ;
  2. se connecte avec un délai maximal (jamais d'attente infinie) ;
  3. vérifie que le serveur répond vraiment ;
  4. en cas d'échec, lève une ErreurConnexion au message clair.
"""
import os
from pathlib import Path

import psycopg
import redis
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import OperationFailure, PyMongoError

# Le .env se trouve à la racine de module_1 (deux niveaux au-dessus de ce fichier).
RACINE_MODULE = Path(__file__).resolve().parents[2]
load_dotenv(RACINE_MODULE / ".env")

# Délai maximal d'attente d'un serveur, en secondes.
DELAI_SECONDES = 3


class ErreurConnexion(Exception):
    """Erreur de connexion ou de configuration, avec un message lisible.

    Le message dit quel service est concerné et la cause probable.
    Il ne contient jamais de mot de passe.
    """


def _lire(nom, defaut=None):
    """Lit une variable d'environnement ; erreur claire si elle manque."""
    valeur = os.environ.get(nom, defaut)
    if not valeur:
        raise ErreurConnexion(
            f"Configuration : la variable {nom} est absente ou vide. "
            f"Vérifie {RACINE_MODULE / '.env'} (modèle : .env.example)."
        )
    return valeur


def connexion_postgres(mot_de_passe=None):
    """Renvoie une connexion PostgreSQL vérifiée.

    Le paramètre mot_de_passe sert uniquement aux tests (simuler un
    mauvais mot de passe sans toucher au .env).
    """
    hote = _lire("POSTGRES_HOST", "localhost")
    port = int(_lire("POSTGRES_PORT", "5432"))
    utilisateur = _lire("POSTGRES_USER")
    base = _lire("POSTGRES_DB")
    secret = mot_de_passe if mot_de_passe is not None else _lire("POSTGRES_PASSWORD")
    try:
        return psycopg.connect(
            host=hote, port=port, dbname=base, user=utilisateur,
            password=secret, connect_timeout=DELAI_SECONDES,
        )
    except psycopg.OperationalError as exc:
        if "password authentication failed" in str(exc):
            cause = (
                "identifiants refusés (rappel : le mot de passe n'est lu "
                "qu'à la première création du volume)"
            )
        else:
            cause = (
                "serveur injoignable (conteneur arrêté, pas encore healthy, "
                "ou port déjà occupé)"
            )
        raise ErreurConnexion(f"PostgreSQL ({hote}:{port}) : {cause}.") from exc


def client_mongo(mot_de_passe=None):
    """Renvoie un client MongoDB vérifié par un ping.

    Créer un MongoClient ne contacte pas le serveur : c'est le ping
    qui prouve que la connexion et l'authentification fonctionnent.
    """
    hote = _lire("MONGO_HOST", "localhost")
    port = int(_lire("MONGO_PORT", "27017"))
    utilisateur = _lire("MONGO_USER")
    secret = mot_de_passe if mot_de_passe is not None else _lire("MONGO_PASSWORD")
    client = MongoClient(
        host=hote, port=port, username=utilisateur, password=secret,
        authSource="admin",  # le compte root est créé dans la base "admin"
        serverSelectionTimeoutMS=DELAI_SECONDES * 1000,
    )
    try:
        client.admin.command("ping")
    except OperationFailure as exc:
        client.close()
        raise ErreurConnexion(
            f"MongoDB ({hote}:{port}) : identifiants refusés "
            "(vérifie le mot de passe et authSource=admin)."
        ) from exc
    except PyMongoError as exc:
        client.close()
        raise ErreurConnexion(
            f"MongoDB ({hote}:{port}) : serveur injoignable "
            "(conteneur arrêté, pas encore healthy, ou port déjà occupé)."
        ) from exc
    return client


def client_redis(mot_de_passe=None):
    """Renvoie un client Redis vérifié par un PING."""
    hote = _lire("REDIS_HOST", "localhost")
    port = int(_lire("REDIS_PORT", "6379"))
    secret = mot_de_passe if mot_de_passe is not None else _lire("REDIS_PASSWORD")
    client = redis.Redis(
        host=hote, port=port, password=secret, decode_responses=True,
        socket_connect_timeout=DELAI_SECONDES, socket_timeout=DELAI_SECONDES,
    )
    try:
        client.ping()
    except redis.exceptions.AuthenticationError as exc:
        client.close()
        raise ErreurConnexion(
            f"Redis ({hote}:{port}) : mot de passe refusé."
        ) from exc
    except redis.exceptions.RedisError as exc:
        client.close()
        raise ErreurConnexion(
            f"Redis ({hote}:{port}) : serveur injoignable "
            "(conteneur arrêté, pas encore healthy, ou port déjà occupé)."
        ) from exc
    return client


def _requetes_de_vie():
    """Une requête minimale par base, pour prouver que tout répond."""
    with connexion_postgres() as conn:
        version = conn.execute("SELECT version()").fetchone()[0]
        print("PostgreSQL :", version[:30])
    mongo = client_mongo()
    print("MongoDB    :", mongo.admin.command("ping"))
    mongo.close()
    cache = client_redis()
    print("Redis      :", cache.ping())
    cache.close()


if __name__ == "__main__":
    try:
        _requetes_de_vie()
    except ErreurConnexion as erreur:
        print(f"ERREUR : {erreur}")
        raise SystemExit(1)

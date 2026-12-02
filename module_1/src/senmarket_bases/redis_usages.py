"""Usages de Redis chez SenMarket (module 1, chapitre 4).

Trois usages, trois structures :
  - panier     : un Hash par client (produit -> quantité), avec expiration ;
  - classement : un Sorted Set par jour (produit -> nombre de vues) ;
  - cache      : résultat d'une requête PostgreSQL gardé quelques secondes
                 (cache-aside).

Règle : Redis ne détient JAMAIS la seule copie d'une donnée qu'on ne sait pas
reconstruire. Le stock n'y est donc pas : il vit dans PostgreSQL.

Le paramètre prefixe sert aux tests et aux expériences : leurs clés ne se
mélangent pas avec les vraies et se nettoient facilement.
"""
import json
import logging
import re
import uuid

import pandas as pd
import redis

journal = logging.getLogger(__name__)

TTL_PANIER = 7 * 24 * 3600       # un panier abandonné disparaît après 7 jours
TTL_CLASSEMENT = 8 * 24 * 3600   # un classement journalier expire après 8 jours
TTL_CACHE = 60                   # un résultat en cache vit 60 secondes


# --------------------------------------------------------------------------
# Panier : un Hash par client
# --------------------------------------------------------------------------

def _cle_panier(client_id, prefixe):
    return f"{prefixe}panier:{client_id}"


def ajouter_au_panier(r, client_id, produit_id, quantite=1, prefixe="", ttl=TTL_PANIER):
    """Ajoute une quantité. HINCRBY est atomique : aucun ajout simultané n'est perdu."""
    if quantite <= 0:
        raise ValueError("La quantité à ajouter doit être positive.")
    cle = _cle_panier(client_id, prefixe)
    pipe = r.pipeline()
    pipe.hincrby(cle, produit_id, quantite)
    pipe.expire(cle, ttl)  # chaque action renouvelle l'expiration
    pipe.execute()


def changer_quantite(r, client_id, produit_id, quantite, prefixe="", ttl=TTL_PANIER):
    """Fixe la quantité d'un produit ; une quantité nulle ou négative le retire."""
    cle = _cle_panier(client_id, prefixe)
    if quantite <= 0:
        r.hdel(cle, produit_id)
    else:
        r.hset(cle, produit_id, quantite)
    r.expire(cle, ttl)  # sans effet si le panier n'existe plus


def retirer_du_panier(r, client_id, produit_id, prefixe=""):
    """Retire un produit du panier."""
    r.hdel(_cle_panier(client_id, prefixe), produit_id)


def lire_panier(r, client_id, prefixe=""):
    """Renvoie le panier sous forme {produit_id: quantité}."""
    return {p: int(q) for p, q in r.hgetall(_cle_panier(client_id, prefixe)).items()}


def vider_panier(r, client_id, prefixe=""):
    """Supprime le panier."""
    r.delete(_cle_panier(client_id, prefixe))


# --------------------------------------------------------------------------
# Classement de popularité : un Sorted Set par jour
# --------------------------------------------------------------------------

def _cle_classement(jour, prefixe):
    return f"{prefixe}popularite:{jour}"


def rejouer_vues(r, fichier_navigation, prefixe="", ttl=TTL_CLASSEMENT):
    """Rejoue les événements vue_produit du Parquet dans un Sorted Set par jour.

    Idempotent : les clés des jours concernés sont supprimées puis recréées,
    donc rejouer deux fois ne double pas les scores.
    Renvoie la liste triée des jours rejoués (format AAAA-MM-JJ).
    """
    nav = pd.read_parquet(fichier_navigation, columns=["type_evenement", "produit_id", "date_evenement"])
    vues = nav[(nav["type_evenement"] == "vue_produit") & nav["produit_id"].notna()].copy()
    vues["jour"] = pd.to_datetime(vues["date_evenement"]).dt.strftime("%Y-%m-%d")
    comptes = vues.groupby(["jour", "produit_id"]).size()
    jours = sorted(vues["jour"].unique())

    pipe = r.pipeline()
    for jour in jours:
        pipe.delete(_cle_classement(jour, prefixe))
    for (jour, produit), nombre in comptes.items():
        pipe.zincrby(_cle_classement(jour, prefixe), int(nombre), produit)
    for jour in jours:
        pipe.expire(_cle_classement(jour, prefixe), ttl)
    pipe.execute()
    return jours


def top_sur_jours(r, jours, n=10, prefixe=""):
    """Top n sur plusieurs jours : somme des scores, puis tri.

    Règle pour les égalités : score décroissant, puis produit_id croissant.
    (Redis ne garantit pas cet ordre : on le fixe nous-mêmes, comme dans le SQL.)
    """
    cles = [_cle_classement(jour, prefixe) for jour in jours]
    temporaire = f"{prefixe}tmp:top:{uuid.uuid4().hex}"
    r.zunionstore(temporaire, cles)  # somme des scores des jours
    scores = r.zrange(temporaire, 0, -1, withscores=True)
    r.delete(temporaire)
    tri = sorted(scores, key=lambda element: (-element[1], element[0]))
    return [(produit, int(score)) for produit, score in tri[:n]]


# --------------------------------------------------------------------------
# Cache-aside devant PostgreSQL
# --------------------------------------------------------------------------

def lire_avec_cache(r, cle, chargeur, ttl=TTL_CACHE):
    """Cache-aside : Redis d'abord, sinon PostgreSQL (le chargeur) puis on range.

    Renvoie (valeur, origine). Origine : "cache", "base", ou
    "base (cache indisponible)" si Redis est tombé : l'application continue.
    """
    try:
        brut = r.get(cle)
        if brut is not None:
            return json.loads(brut), "cache"
    except redis.exceptions.RedisError as exc:
        journal.warning("Redis indisponible (%s) : lecture directe dans PostgreSQL", exc)
        return chargeur(), "base (cache indisponible)"
    valeur = chargeur()
    try:
        r.set(cle, json.dumps(valeur, ensure_ascii=False), ex=ttl)
    except redis.exceptions.RedisError as exc:
        journal.warning("Redis indisponible en écriture (%s) : valeur non mise en cache", exc)
    return valeur, "base"


def _valider_schema(schema):
    if not re.fullmatch(r"[a-z_][a-z0-9_]*", schema):
        raise ValueError(f"Nom de schéma invalide : {schema!r}")


def top_produits_sql(conn, schema, n=10):
    """Les n produits les plus vendus (requête lourde : jointure + agrégation)."""
    _valider_schema(schema)
    lignes = conn.execute(
        f"SELECT p.produit_id, p.nom_produit, sum(l.quantite) AS quantite_vendue "
        f"FROM {schema}.lignes_commande l JOIN {schema}.produits p USING (produit_id) "
        f"GROUP BY p.produit_id, p.nom_produit "
        f"ORDER BY quantite_vendue DESC, p.produit_id LIMIT %s", (n,)).fetchall()
    return [[produit, nom, int(quantite)] for produit, nom, quantite in lignes]


def fiche_produit_sql(conn, schema, produit_id):
    """Fiche d'un produit. Le STOCK n'en fait volontairement pas partie : il change
    à chaque vente et ne doit jamais être mis en cache."""
    _valider_schema(schema)
    ligne = conn.execute(
        f"SELECT produit_id, nom_produit, categorie, prix_catalogue_xof "
        f"FROM {schema}.produits WHERE produit_id = %s", (produit_id,)).fetchone()
    return list(ligne) if ligne else None

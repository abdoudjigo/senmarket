-- Schéma de SenMarket : 8 tables avec les règles qui refusent l'incohérence.
-- Paramètre : le nom du schéma (principal ou volume), passé par psql -v schema=...
-- ATTENTION : ce script SUPPRIME puis recrée le schéma (toutes les données partent).
--
-- Ordre de création = ordre des dépendances : un parent avant ses enfants.

DROP SCHEMA IF EXISTS :schema CASCADE;
CREATE SCHEMA :schema;
SET search_path TO :schema;

-- Types : identifiants en TEXT (ex. CLI0000001), argent en BIGINT (francs CFA
-- entiers, jamais FLOAT), DATE quand seul le jour compte, TIMESTAMPTZ quand
-- l'instant compte. cree_le / modifie_le : colonnes d'audit, remplies à
-- l'insertion ; elles serviront aux chargements incrémentaux du module 3.

CREATE TABLE clients (
    client_id        TEXT PRIMARY KEY,
    nom_client       TEXT NOT NULL,
    email            TEXT,               -- facultatif
    telephone        TEXT,               -- facultatif
    ville            TEXT NOT NULL,
    region           TEXT NOT NULL,
    date_inscription DATE NOT NULL,
    cree_le          TIMESTAMPTZ NOT NULL DEFAULT now(),
    modifie_le       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE vendeurs (
    vendeur_id   TEXT PRIMARY KEY,
    nom_vendeur  TEXT NOT NULL,
    ville        TEXT NOT NULL,
    region       TEXT NOT NULL,
    cree_le      TIMESTAMPTZ NOT NULL DEFAULT now(),
    modifie_le   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE produits (
    produit_id         TEXT PRIMARY KEY,
    nom_produit        TEXT NOT NULL,
    categorie          TEXT NOT NULL,
    vendeur_id         TEXT NOT NULL REFERENCES vendeurs (vendeur_id),
    prix_catalogue_xof BIGINT NOT NULL CHECK (prix_catalogue_xof > 0),
    actif              BOOLEAN NOT NULL,
    stock              INTEGER NOT NULL DEFAULT 0 CHECK (stock >= 0),  -- filet de sécurité
    cree_le            TIMESTAMPTZ NOT NULL DEFAULT now(),
    modifie_le         TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ON DELETE RESTRICT : supprimer un client (ou une commande) qui a un
-- historique est REFUSÉ. On ne laisse jamais une suppression effacer en
-- silence des commandes, des lignes ou des paiements.
CREATE TABLE commandes (
    commande_id   TEXT PRIMARY KEY,
    client_id     TEXT NOT NULL REFERENCES clients (client_id) ON DELETE RESTRICT,
    date_commande DATE NOT NULL,
    statut        TEXT NOT NULL CHECK (statut IN ('livree', 'expediee', 'en_cours', 'annulee')),
    cree_le       TIMESTAMPTZ NOT NULL DEFAULT now(),
    modifie_le    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE lignes_commande (
    ligne_commande_id TEXT PRIMARY KEY,
    commande_id       TEXT NOT NULL REFERENCES commandes (commande_id) ON DELETE RESTRICT,
    produit_id        TEXT NOT NULL REFERENCES produits (produit_id),
    quantite          INTEGER NOT NULL CHECK (quantite > 0),
    prix_unitaire_xof BIGINT NOT NULL CHECK (prix_unitaire_xof > 0),
    montant_xof       BIGINT NOT NULL CHECK (montant_xof >= 0),
    cree_le           TIMESTAMPTZ NOT NULL DEFAULT now(),
    modifie_le        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE paiements (
    paiement_id           TEXT PRIMARY KEY,
    commande_id           TEXT NOT NULL REFERENCES commandes (commande_id) ON DELETE RESTRICT,
    methode_paiement      TEXT NOT NULL CHECK (methode_paiement IN ('wave', 'orange_money', 'carte', 'especes')),
    statut_paiement       TEXT NOT NULL CHECK (statut_paiement IN ('reussi', 'echoue', 'en_attente')),
    montant_xof           BIGINT NOT NULL CHECK (montant_xof >= 0),
    date_paiement         DATE NOT NULL,
    -- Numéro de reçu de l'opérateur. UNIQUE accepte plusieurs NULL (espèces),
    -- mais refuse deux textes identiques, y compris deux textes vides.
    reference_transaction TEXT UNIQUE,
    cree_le               TIMESTAMPTZ NOT NULL DEFAULT now(),
    modifie_le            TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE avis (
    avis_id     TEXT PRIMARY KEY,
    client_id   TEXT NOT NULL REFERENCES clients (client_id),
    produit_id  TEXT NOT NULL REFERENCES produits (produit_id),
    commande_id TEXT NOT NULL REFERENCES commandes (commande_id),
    note        SMALLINT NOT NULL CHECK (note BETWEEN 1 AND 5),
    date_avis   DATE NOT NULL,
    commentaire TEXT,
    cree_le     TIMESTAMPTZ NOT NULL DEFAULT now(),
    modifie_le  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Navigation : client_id et produit_id sont facultatifs (sessions anonymes,
-- événements sans produit), donc pas de NOT NULL sur ces deux colonnes.
CREATE TABLE navigation (
    evenement_id    TEXT PRIMARY KEY,
    session_id      TEXT NOT NULL,
    client_id       TEXT REFERENCES clients (client_id),
    produit_id      TEXT REFERENCES produits (produit_id),
    type_evenement  TEXT NOT NULL CHECK (type_evenement IN ('vue_produit', 'ajout_panier', 'debut_paiement')),
    date_evenement  TIMESTAMPTZ NOT NULL,
    cree_le         TIMESTAMPTZ NOT NULL DEFAULT now(),
    modifie_le      TIMESTAMPTZ NOT NULL DEFAULT now()
);

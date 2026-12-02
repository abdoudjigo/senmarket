# Module 1 : guide des fichiers

À lire quand on est perdu. Pour chaque fichier : son rôle, ce qu'il lit,
ce qu'il écrit, comment le lancer, comment le tester.
Tout se lance depuis module_1/ (raccourci : sm1).

## Le chemin d'une donnée

    Parquet du module 0 ──┐
    (data/processed)      ├─► charger_postgres.py ──► PostgreSQL
    enrichissement.py ────┘     (schéma créé avant par 01_schema.sql)
    (bases_enriched)
    connexions.py : le badge d'accès utilisé par tous les scripts

## Démarrage d'une séance de travail (toujours dans cet ordre)

    sudo systemctl start docker     # si Docker n'est pas démarré
    sm1                             # aller dans module_1
    source ../.venv/bin/activate    # activer l'environnement Python
    dc up -d --wait                 # allumer les bases, attendre healthy
    dc ps                           # contrôle : trois services healthy

Fin de séance : `dc stop` (garde les données). Jamais `dc down -v`
sauf pour repartir de zéro volontairement.

## Les fichiers, un par un

| Fichier | Rôle | Lit | Écrit |
|---|---|---|---|
| infra/docker-compose.yml | Décrit les 3 bases en conteneurs | .env | rien |
| .env | Mots de passe (jamais commité) | | |
| src/senmarket_bases/connexions.py | Donne les connexions aux 3 bases | .env | rien |
| src/senmarket_bases/enrichissement.py | Fabrique stock, catalogue, commentaires, références | data/processed/ | bases_enriched/ |
| sql/01_schema.sql | Crée les 8 tables vides avec leurs règles | | PostgreSQL |
| sql/02_epreuves_contraintes.sql | Tente des insertions interdites (tout annulé) | | rien (ROLLBACK) |
| src/senmarket_bases/charger_postgres.py | Charge les 8 tables : rapide, relançable, tout ou rien, vérifié | data/processed/ + bases_enriched/ | PostgreSQL |
| scripts/mesure_copy.py | Mesure COPY contre une boucle d'INSERT | | table temporaire |
| tests/*.py | Prouvent que tout se comporte bien, succès ET erreurs | | schéma jetable |

## Les commandes pour chaque fichier

    # 1. Connexions : requête de vie sur les trois bases
    PYTHONPATH=src python -m senmarket_bases.connexions

    # 2. Enrichissement : fabrique les 4 fichiers
    PYTHONPATH=src python -m senmarket_bases.enrichissement --run-date 2026-10-29

    # 3. Schéma : crée (ou recrée VIDE) les tables d'un schéma
    dc exec -T postgres sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB -v ON_ERROR_STOP=1 -v schema=principal' < sql/01_schema.sql

    # 4. Épreuves des contraintes : voir les refus de PostgreSQL
    dc exec -T postgres sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB -v schema=principal' < sql/02_epreuves_contraintes.sql

    # 5. Chargeur : peut être relancé autant de fois qu'on veut
    PYTHONPATH=src python -m senmarket_bases.charger_postgres --run-date 2026-10-29 --schema principal

    # 6. Tous les tests
    python -m pytest -q -v

## Règles à retenir

- Le schéma (3) EFFACE les tables : à lancer avant le chargeur, pas après.
- Le chargeur (5) vide puis recharge : relancer ne crée jamais de doublon.
- Ordre logique : bases allumées → enrichissement → schéma → chargeur → tests.
- Un test qui échoue avec "serveur injoignable" = les bases ne sont pas
  allumées, pas un bug du code.
- Les tests utilisent un schéma jetable (test_chargement) : ils ne touchent
  jamais à principal.

## Erreurs rencontrées (et leur sens)

- `dc: invalid option -- 'd'` : dc est ici la calculatrice GNU. L'alias
  manque : il doit être dans ~/.bashrc, puis `source ~/.bashrc`.
- `serveur injoignable` : Docker arrêté ou conteneur pas encore healthy.
- `connection ... No such file or directory` : la base n'est pas prête.
- `relation ... does not exist` : la base répond, la table n'existe pas.

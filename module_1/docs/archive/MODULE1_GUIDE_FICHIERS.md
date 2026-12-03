# Module 1 : guide des fichiers

À lire quand on est perdu. Pour chaque fichier : son rôle, ce qu'il lit,
ce qu'il écrit, comment le lancer, comment le tester.
Tout se lance depuis module_1/ (raccourci : sm1).

## 1. Le chemin d'une donnée

    Parquet du module 0 (data/processed/date=...)
            |
            |---> enrichissement.py ---> bases_enriched/date=.../
            |        (stock, catalogue, commentaires, références)
            |                |
            +--------+-------+
                     |
        +------------+-------------+
        |                          |
   charger_postgres.py        charger_mongo.py
   (8 tables, schéma          (produits + avis,
    principal ou volume)       base senmarket_<nom>)
        |                          |
   PostgreSQL                  MongoDB

    Redis : rien à charger. Il se remplit en fonctionnant (paniers, cache) ou
            en rejouant la navigation (classement).
    DuckDB : lit les Parquet directement, ne stocke rien.
    connexions.py : le badge d'accès, utilisé par TOUS les scripts Python.

## 2. Qui importe qui (les dépendances entre fichiers)

    connexions.py        <-- charger_postgres, charger_mongo, scripts, tests
    enrichissement.py    <-- charger_postgres, charger_mongo, experience_redis,
                             experience_duckdb (chemins DOSSIER_PROCESSED, DOSSIER_SORTIE)
    redis_usages.py      <-- experience_redis, test_redis_usages
    01_schema.sql        <-- doit être exécuté AVANT charger_postgres.py

Règle : seul connexions.py lit le .env. Aucun autre fichier ne voit un mot de passe.

## 3. Démarrage d'une séance de travail (toujours dans cet ordre)

    sudo systemctl start docker     # si Docker n'est pas démarré
    sm1                             # aller dans module_1
    source ../.venv/bin/activate    # activer l'environnement Python
    dc up -d --wait                 # allumer les bases, attendre "healthy"
    dc ps                           # contrôle : trois services healthy

Fin de séance : `dc stop` (garde les données). Jamais `dc down -v` sauf pour
repartir de zéro volontairement (efface PostgreSQL, MongoDB, Redis).

## 4. Les fichiers, un par un

### Infrastructure
| Fichier | Rôle | Lit | Écrit |
|---|---|---|---|
| infra/docker-compose.yml | Décrit les 3 bases en conteneurs (ports sur 127.0.0.1, volumes, healthchecks) | .env | rien |
| .env | Mots de passe, JAMAIS commité | | |
| .env.example | Modèle sans valeurs, versionné | | |
| pytest.ini | Dit à pytest où est le code (src) et les tests | | |

### Code (src/senmarket_bases/)
| Fichier | Rôle | Lit | Écrit |
|---|---|---|---|
| connexions.py | Donne les connexions PostgreSQL, MongoDB, Redis, vérifiées (ping, délai 3 s, ErreurConnexion claire) | .env | rien |
| enrichissement.py | Fabrique stock, catalogue, commentaires, références de transaction (reproductible) | data/processed/ | bases_enriched/ |
| charger_postgres.py | Charge les 8 tables : COPY, TRUNCATE + COPY en une transaction, vérification comptes et sommes | Parquet + bases_enriched/ | PostgreSQL |
| charger_mongo.py | Charge produits et avis : collection temporaire, validateur, vérification, rename | bases_enriched/ + avis.parquet | MongoDB |
| redis_usages.py | Panier (Hash + TTL), classement (Sorted Set), cache-aside | Redis, PostgreSQL | Redis |

### SQL et Mongo
| Fichier | Rôle | Écrit |
|---|---|---|
| sql/01_schema.sql | Crée les 8 tables avec leurs règles. EFFACE le schéma s'il existe | PostgreSQL |
| sql/02_epreuves_contraintes.sql | Tente des insertions interdites ; tout est annulé (ROLLBACK) | rien |
| sql/20_index.sql | Avant/après d'un index avec EXPLAIN ANALYZE (crée l'index) | PostgreSQL (index) |
| mongo/requetes.js | Requêtes d'Ibou : attributs, moyenne des notes, $lookup | rien (lecture) |

### Scripts d'expérience (scripts/) : chacun prouve quelque chose
| Fichier | Ce qu'il prouve | Résultat de référence |
|---|---|---|
| mesure_copy.py | COPY contre boucle d'INSERT | 1,41 s contre 0,01 s (103 fois) |
| experience_double_vente.py | Deux acheteurs, un article, 4 variantes | 200, 200, 0, 0 doubles ventes |
| experience_atomicite.py | Plantage entre commande et paiement | 100 orphelines sans transaction, 0 avec |
| controle_croise_avis.py | Moyenne des notes identique dans Mongo et PostgreSQL | 0 écart |
| experience_redis.py | Top 10 Redis = SQL ; latences du cache | identiques ; 41,38 ms -> 0,18 ms |
| experience_duckdb.py | PostgreSQL contre DuckDB, mêmes résultats | 3 requêtes identiques, 1,5 à 3,5 fois |

Ces scripts nettoient derrière eux (lignes d'expérience supprimées, clés Redis
préfixées exp:). Ils ne touchent pas à tes vraies données.

### Tests (tests/) : 27 tests
| Fichier | Nb | Ce qu'il vérifie |
|---|---|---|
| test_connexions.py | 7 | réussite, mauvais mot de passe, variable absente |
| test_enrichissement.py | 7 | reproductibilité (sha256), invariants, partition inexistante |
| test_charger_postgres.py | 7 | comptes, NULL des espèces, idempotence, atomicité, erreurs |
| test_redis_usages.py | 6 | panier, expiration, classement, cache, Redis en panne |

LACUNE ASSUMÉE : charger_mongo.py n'a pas de fichier de tests. Il est prouvé
par exécution (deux chargements, validateur, contrôle croisé) mais pas par
pytest. À ajouter si le temps le permet.

### Documentation (docs/)
| Fichier | Contenu |
|---|---|
| MODULE1_NOTES.md | Les concepts, chapitre par chapitre (c'est quoi, pourquoi, preuve) |
| MESURES.md | Toutes les sorties chiffrées des expériences |
| CONTRAINTES.md | Les vrais messages de refus de PostgreSQL |
| DECISIONS_MODULE1.md | La fiche de décision : où vit chaque donnée et pourquoi |
| MODULE1_GUIDE_FICHIERS.md | Ce fichier |

## 5. Reconstruire depuis zéro (ordre exact)

    # 1. Bases allumées
    dc up -d --wait

    # 2. Partition de référence (petite) : enrichir, schéma, charger
    PYTHONPATH=src python -m senmarket_bases.enrichissement --run-date 2026-10-29
    dc exec -T postgres sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB -v ON_ERROR_STOP=1 -v schema=principal' < sql/01_schema.sql
    PYTHONPATH=src python -m senmarket_bases.charger_postgres --run-date 2026-10-29 --schema principal
    PYTHONPATH=src python -m senmarket_bases.charger_mongo --run-date 2026-10-29 --base principal

    # 3. Partition volume (grosse) : générer d'abord avec le module 0
    ( cd "$SM_DIR" && .venv/bin/python -m module_0.run_pipeline --run-date 2026-11-02 --generer --rows 200000 --defauts tous --sans-tests )
    PYTHONPATH=src python -m senmarket_bases.enrichissement --run-date 2026-11-02
    dc exec -T postgres sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB -v ON_ERROR_STOP=1 -v schema=volume' < sql/01_schema.sql
    PYTHONPATH=src python -m senmarket_bases.charger_postgres --run-date 2026-11-02 --schema volume
    PYTHONPATH=src python -m senmarket_bases.charger_mongo --run-date 2026-11-02 --base volume

    # 4. Tout contrôler
    python -m pytest -q             # 27 passed

## 6. Rejouer les preuves (pour la soutenance)

    # Connexions : requête de vie sur les trois bases
    PYTHONPATH=src python -m senmarket_bases.connexions

    # Contraintes : voir PostgreSQL refuser
    dc exec -T postgres sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB -v schema=principal' < sql/02_epreuves_contraintes.sql

    # Idempotence : relancer deux fois, toujours 3333 clients
    PYTHONPATH=src python -m senmarket_bases.charger_postgres --run-date 2026-10-29 --schema principal

    # Double vente et atomicité
    PYTHONPATH=src python scripts/experience_double_vente.py --schema principal
    PYTHONPATH=src python scripts/experience_atomicite.py --schema principal

    # Index : plan avant/après
    dc exec -T postgres sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB -v ON_ERROR_STOP=1 -v schema=volume' < sql/20_index.sql

    # MongoDB : requêtes, puis contrôle croisé avec PostgreSQL
    dc exec -T mongo sh -c 'mongosh -u $MONGO_INITDB_ROOT_USERNAME -p $MONGO_INITDB_ROOT_PASSWORD --authenticationDatabase admin --quiet --file /dev/stdin' < mongo/requetes.js
    PYTHONPATH=src python scripts/controle_croise_avis.py

    # Redis : classement, cache, puis panne
    PYTHONPATH=src python scripts/experience_redis.py
    dc stop redis ; dc start redis ; dc up -d --wait

    # DuckDB : la course
    PYTHONPATH=src python scripts/experience_duckdb.py

## 7. Questions du jury : quelle preuve montrer

| Question | Preuve à rejouer |
|---|---|
| Relance ton chargeur deux fois : pas de doublon | charger_postgres deux fois, puis count(*) |
| Provoque une double vente, puis montre qu'elle n'a plus lieu | experience_double_vente.py |
| Montre le plan d'une requête avant et après son index | 20_index.sql |
| Coupe Redis : que voit le client ? | stop redis + "base (cache indisponible)" |
| Pourquoi cet attribut est dans MongoDB et pas dans PostgreSQL ? | requête $exists : 35 produits sur 40 sans specs |
| Que se passe-t-il si je supprime un client qui a des commandes ? | épreuve 5 : RESTRICT refuse |
| Ton top 10 Redis et ton top 10 SQL diffèrent ? | experience_redis.py : égalités par id croissant |
| Refais cette requête en DuckDB et prouve que c'est pareil | experience_duckdb.py : empreintes identiques |

## 8. Règles à retenir

- Le schéma (01_schema.sql) EFFACE les tables : à lancer avant le chargeur.
- Les chargeurs (PostgreSQL et Mongo) vident puis rechargent : relancer ne crée
  jamais de doublon.
- charger_mongo sur "volume" supprime l'index posé à la main : le recréer.
- Les tests utilisent un schéma jetable (test_chargement) et des clés Redis
  préfixées test: : ils ne touchent pas aux vraies données.
- Un test qui échoue avec "serveur injoignable" = bases non allumées, pas un
  bug du code.
- Redis ne détient jamais la seule copie d'une donnée non reconstruisible.

## 9. Erreurs rencontrées (et leur sens)

- `dc: invalid option -- 'd'` : dc est la calculatrice GNU. L'alias manque dans
  ~/.bashrc : `source ~/.bashrc`.
- `serveur injoignable` : Docker arrêté ou conteneur pas encore healthy.
- `connection ... No such file or directory` : la base n'est pas prête.
- `relation ... does not exist` : la base répond, la table n'existe pas.
- `Authentication failed` (Mongo, Postgres) : mot de passe lu seulement à la
  création du volume. `dc down -v` puis `dc up -d --wait`.
- `sm0 --rows N` : réécrit la partition de référence (date figée, --ecraser).
  Pour une autre partition, appeler run_pipeline directement.
- Résultat DIFFÉRENT entre PostgreSQL et DuckDB sur un tri : l'ordre des
  accents diffère (É avec E contre après Z). Comparer le contenu, pas l'ordre.

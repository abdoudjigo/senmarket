# Module 1 : le guide (comment ça marche, comment le lancer)

## L'histoire en cinq phrases
1. Le Module 0 a produit 8 fichiers Parquet propres (data/processed/).
2. enrichissement.py ajoute ce qui manquait : stock, attributs, commentaires, références de paiement.
3. Les chargeurs rangent chaque donnée dans la bonne base : PostgreSQL (argent, stock), MongoDB (fiches variables), Redis (vitesse).
4. DuckDB lit les Parquet directement, pour analyser sans toucher aux bases.
5. Tout passe par connexions.py, le seul fichier qui lit le .env.

## La carte
    data/processed/date=...  (Parquet, module 0, lu seulement)
            |
            +--> enrichissement.py --> bases_enriched/date=.../
            |                                |
            +----------+---------------------+
                       |
          charger_postgres.py        charger_mongo.py
                       |                     |
                  PostgreSQL              MongoDB          Redis : se remplit en fonctionnant
                                                           DuckDB : lit les Parquet, ne stocke rien

Règle : le module 1 écrit chez lui (bases_enriched/) et dans les bases, jamais dans data/.
Deux partitions : 2026-10-29 = petite, schéma "principal" (la logique) ;
2026-11-02 = grosse, schéma "volume" (les mesures de vitesse).

## Les fichiers (ce que chacun lit et écrit)
| Fichier | Rôle | Lit | Écrit |
|---|---|---|---|
| infra/docker-compose.yml | allume les 3 bases | .env | rien |
| src/senmarket_bases/connexions.py | donne les 3 connexions, vérifiées | .env | rien |
| src/senmarket_bases/enrichissement.py | fabrique stock, catalogue, commentaires, références | Parquet | bases_enriched/ |
| src/senmarket_bases/charger_postgres.py | charge 8 tables, sans doublon, tout ou rien | Parquet + enrichi | PostgreSQL |
| src/senmarket_bases/charger_mongo.py | charge produits et avis, avec validateur | enrichi | MongoDB |
| src/senmarket_bases/redis_usages.py | panier, classement, cache | PostgreSQL | Redis |
| sql/01_schema.sql | crée les tables (EFFACE le schéma s'il existe) | | PostgreSQL |
| sql/02_epreuves_contraintes.sql | tente des insertions interdites (ROLLBACK) | | rien |
| sql/20_index.sql | avant/après d'un index | | PostgreSQL |
| mongo/requetes.js | requêtes d'Ibou | | rien |
| scripts/experience_*.py, mesure_copy.py, controle_croise_avis.py | chacun PROUVE une chose | | rien (ils nettoient) |
| tests/ | 27 tests | | schéma jetable |

## Démarrer une séance (toujours dans cet ordre)
    sudo systemctl start docker
    sm1
    source ../.venv/bin/activate
    dc up -d --wait        # attention : "-d" collé, pas "- d"
    dc ps                  # trois services healthy

Fin de séance : dc stop. Jamais "dc down -v" (efface les données).

## Tout reconstruire depuis zéro
    dc up -d --wait
    PYTHONPATH=src python -m senmarket_bases.enrichissement --run-date 2026-10-29
    dc exec -T postgres sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB -v ON_ERROR_STOP=1 -v schema=principal' < sql/01_schema.sql
    PYTHONPATH=src python -m senmarket_bases.charger_postgres --run-date 2026-10-29 --schema principal
    PYTHONPATH=src python -m senmarket_bases.charger_mongo --run-date 2026-10-29 --base principal
    python -m pytest -q    # 27 passed
Partition volume : même chose avec --run-date 2026-11-02 et le schéma "volume"
(générer d'abord les données : run_pipeline du module 0, --rows 200000, sans --ecraser).

## Voir chaque preuve (une commande chacune)
| Je veux voir... | Commande | Attendu |
|---|---|---|
| les 3 bases répondre | PYTHONPATH=src python -m senmarket_bases.connexions | 3 lignes |
| PostgreSQL refuser | dc exec -T postgres sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB -v schema=principal' < sql/02_epreuves_contraintes.sql | 8 refus |
| l'idempotence | relancer charger_postgres, puis SELECT count(*) FROM principal.clients | 3333, pas 6666 |
| la double vente | PYTHONPATH=src python scripts/experience_double_vente.py --schema principal | 200, 200, 0, 0 |
| l'atomicité | PYTHONPATH=src python scripts/experience_atomicite.py --schema principal | 100 puis 0 |
| un index | dc exec -T postgres sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB -v ON_ERROR_STOP=1 -v schema=volume' < sql/20_index.sql | Seq Scan 22 ms, puis Index Scan 0,05 ms |
| MongoDB et PostgreSQL d'accord | PYTHONPATH=src python scripts/controle_croise_avis.py | écarts : 0 |
| Redis et SQL d'accord, le cache | PYTHONPATH=src python scripts/experience_redis.py | top 10 identiques |
| Redis qui repart vide | dc restart redis puis compter les clés | 0 clé |
| DuckDB et PostgreSQL d'accord | PYTHONPATH=src python scripts/experience_duckdb.py | 3 lignes identiques |

## Quand ça casse
- "no such service: -" : espace de trop dans "- d". Écrire "-d".
- "dc: invalid option" : l'alias dc manque (source ~/.bashrc).
- "serveur injoignable" : Docker arrêté ou bases pas encore healthy.
- "Authentication failed" : le mot de passe n'est lu qu'à la création du volume (dc down -v, puis dc up -d --wait).
- sm0 --rows N : réécrit la partition de référence. Pour une autre date, appeler run_pipeline directement.

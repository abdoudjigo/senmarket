# Module 1 : ranger chaque donnée dans la bonne base

## Ce que raconte le module
1. Le module 0 a produit 8 fichiers Parquet propres dans `data/processed/`.
2. `enrichissement.py` ajoute ce qui manquait : stock, attributs produits, commentaires, références de paiement.
3. Les chargeurs rangent chaque donnée dans la bonne base : PostgreSQL (argent, stock), MongoDB (fiches de forme variable), Redis (vitesse).
4. DuckDB lit les Parquet directement, pour analyser sans toucher aux bases.
5. Chaque script de `scripts/` prouve une chose (double vente, atomicité, index, cache…), avec de vrais chiffres.

## La carte : qui lit quoi, qui écrit où
    module_1/.env ──lu par──> infra/docker-compose.yml (allume les 3 bases)
                  ──lu par──> connexions.py (le SEUL fichier Python qui lit le .env, tous les autres l'importent)

    data/processed/date=X/  (Parquet du module 0, lu seulement)
            │
            ├──> enrichissement.py ──écrit──> module_1/bases_enriched/date=X/
            │                                        │
            ├──────────────┬─────────────────────────┤
            ▼              ▼                         ▼
     charger_postgres.py                     charger_mongo.py
            │                                        │
       PostgreSQL ──lu par──> redis_usages.py     MongoDB
                                   │
                                 Redis  (se remplit en fonctionnant, repart vide au redémarrage)

     DuckDB : lit data/processed/ directement, ne stocke rien

Règle : le module 1 écrit chez lui (`bases_enriched/`) et dans les bases, jamais dans `data/`.
Deux partitions : `2026-10-29` = petite, schéma `principal` (la logique) ;
`2026-11-02` = grosse (200 000 lignes), schéma `volume` (les mesures de vitesse).

## Les fichiers
| Fichier | Rôle | Lit | Écrit |
|---|---|---|---|
| infra/docker-compose.yml | allume PostgreSQL, MongoDB, Redis | .env | rien |
| src/senmarket_bases/connexions.py | donne les 3 connexions, vérifiées | .env | rien |
| src/senmarket_bases/enrichissement.py | fabrique stock, catalogue, commentaires, références | Parquet | bases_enriched/ |
| src/senmarket_bases/charger_postgres.py | charge les 8 tables, sans doublon, tout ou rien | Parquet + enrichi | PostgreSQL |
| src/senmarket_bases/charger_mongo.py | charge produits et avis, avec validateur | enrichi | MongoDB |
| src/senmarket_bases/redis_usages.py | panier, classement, cache | PostgreSQL | Redis |
| sql/01_schema.sql | crée les tables (EFFACE le schéma s'il existe) | | PostgreSQL |
| sql/02_epreuves_contraintes.sql | tente 8 insertions interdites puis ROLLBACK | | rien |
| sql/20_index.sql | mesure avant / après un index | | PostgreSQL |
| mongo/requetes.js | requêtes MongoDB (filtres, agrégations) | | rien |
| scripts/*.py | chacun prouve une chose (voir plus bas) | bases | rien (ils nettoient derrière eux) |
| tests/ | 27 tests (connexions, enrichissement, chargement, Redis) | | schéma jetable |

## Démarrer une séance
Toutes les commandes se lancent depuis `module_1/`.

    sudo systemctl start docker
    cd ~/"Documents/Orange Digital center/Parcours/senmarket/module_1"   # raccourci : sm1
    source ../.venv/bin/activate
    dc up -d --wait        # "-d" collé, pas "- d"
    dc ps                  # trois services "healthy"

`dc` est un raccourci de mon `~/.bashrc`. La vraie commande :

    docker compose --env-file .env -f infra/docker-compose.yml up -d --wait

Fin de séance : `dc stop`. Jamais `dc down -v` (efface les données des bases).
Première fois : `cp .env.example .env` puis remplir les mots de passe.

## Tout relancer depuis zéro
    dc up -d --wait
    PYTHONPATH=src python -m senmarket_bases.enrichissement --run-date 2026-10-29
    dc exec -T postgres sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB -v ON_ERROR_STOP=1 -v schema=principal' < sql/01_schema.sql
    PYTHONPATH=src python -m senmarket_bases.charger_postgres --run-date 2026-10-29 --schema principal
    PYTHONPATH=src python -m senmarket_bases.charger_mongo   --run-date 2026-10-29 --base principal
    python -m pytest -q    # tout vert

Partition volume : mêmes commandes avec `--run-date 2026-11-02`, `schema=volume`, `--base volume`.
Si elle n'existe pas encore, la générer d'abord depuis la racine :
`python -m module_0.run_pipeline --run-date 2026-11-02 --generer --rows 200000 --defauts tous`.

## Voir que ça marche
| Je veux voir... | Commande | Attendu |
|---|---|---|
| les 3 bases répondre | `PYTHONPATH=src python -m senmarket_bases.connexions` | 3 lignes OK |
| PostgreSQL refuser l'interdit | `dc exec -T postgres sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB -v schema=principal' < sql/02_epreuves_contraintes.sql` | ERROR sur FOREIGN KEY, CHECK, UNIQUE, NOT NULL, RESTRICT ; deux NULL acceptés |
| l'idempotence | relancer `charger_postgres` puis `dc exec postgres sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB -c "SELECT count(*) FROM principal.clients"'` | 3333, pas 6666 |
| la double vente | `PYTHONPATH=src python scripts/experience_double_vente.py --schema principal` | naïf 200, transaction seule 200, update atomique 0, select for update 0 |
| l'atomicité | `PYTHONPATH=src python scripts/experience_atomicite.py --schema principal` | 100 orphelines sans transaction, 0 avec |
| COPY contre INSERT | `PYTHONPATH=src python scripts/mesure_copy.py` | 1,41 s contre 0,01 s (~100 fois) |
| un index PostgreSQL | `dc exec -T postgres sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB -v ON_ERROR_STOP=1 -v schema=volume' < sql/20_index.sql` | Seq Scan ~20 ms, puis Index Scan ~0,05 ms |
| les requêtes MongoDB | `dc exec -T mongo sh -c 'mongosh -u $MONGO_INITDB_ROOT_USERNAME -p $MONGO_INITDB_ROOT_PASSWORD --authenticationDatabase admin --quiet --file /dev/stdin' < mongo/requetes.js` | téléphones ≥ 6 Go, produits sans specs, notes moyennes |
| MongoDB et PostgreSQL d'accord | `PYTHONPATH=src python scripts/controle_croise_avis.py` | écarts : 0 |
| Redis et SQL d'accord + le cache | `PYTHONPATH=src python scripts/experience_redis.py` | top 10 identiques ; top produits 41 ms → 0,18 ms (hit 99,5 %) ; fiche produit : cache plus lent |
| Redis qui repart vide | `dc restart redis` puis `PYTHONPATH=src python -c "from senmarket_bases.connexions import client_redis; print(client_redis().dbsize())"` | 0 |
| DuckDB et PostgreSQL d'accord | `PYTHONPATH=src python scripts/experience_duckdb.py` | 3 requêtes identiques, DuckDB 1,5 à 3,5 fois plus rapide |
| les tests | `python -m pytest -q` | tout vert |

## Quand ça casse
- « no such service: - » : espace de trop dans `- d`. Écrire `-d`.
- « dc: invalid option » : l'alias manque, faire `source ~/.bashrc`.
- « serveur injoignable » : Docker arrêté, ou bases pas encore healthy (`dc ps`).
- « Authentication failed » : le mot de passe n'est lu qu'à la création du volume. Recréer : `dc down -v` puis `dc up -d --wait` (efface les données, tout recharger).
- `sm0 --rows N` réécrit la partition 2026-10-29 : pour une autre date, appeler `run_pipeline` directement.
- DuckDB « DIFFÉRENT » sur une requête triée : tri des accents différent (É). On compare l'empreinte du contenu trié.

## Questions du jury
| Question | Réponse courte |
|---|---|
| Pourquoi le stock dans PostgreSQL et pas Redis ? | Cohérence stricte : UPDATE atomique = 0 double vente. Redis repart vide au redémarrage. |
| Une transaction suffit contre la double vente ? | Non : 200 doubles ventes sur 200. Elle donne le tout ou rien, pas l'ordre. Il faut `UPDATE ... WHERE stock >= 1`. |
| Pourquoi MongoDB ? | Fiches de forme variable (35 produits sur 40 sans specs). Honnêtement : à 40 produits, JSONB dans PostgreSQL suffirait. |
| Pourquoi Redis ? | Mesuré : top produits 41 ms → 0,18 ms. Mais pas partout : sur la fiche produit, le cache est plus lent. |
| Si Redis tombe ? | Tout continue via PostgreSQL, en plus lent ; les paniers sont perdus. |
| Si PostgreSQL tombe ? | Plus de commandes ni de paiements : la panne la plus grave. |
| Pourquoi DuckDB ? | Explorer les Parquet sans serveur et sans toucher à la production ; mêmes résultats, 1,5 à 3,5 fois plus vite. |
| Rechargé deux fois, des doublons ? | Non : 3333 clients, pas 6666 (chargement idempotent). |

Non fait, assumé : Cassandra, HBase, Neo4j ; sessions Redis ; persistance AOF ; cache stampede ; mémoire pleine.

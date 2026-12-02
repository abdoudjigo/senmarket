-- Avant/après d'un index (module 1, chapitre 2.5).
-- Requête : les lignes d'une commande. commande_id est une clé étrangère de
-- lignes_commande : PostgreSQL ne crée PAS d'index automatiquement dessus.
SET search_path TO :schema;
\timing off
DROP INDEX IF EXISTS idx_lignes_commande_commande;
ANALYZE lignes_commande;  -- statistiques à jour, sinon le planificateur se trompe

-- On choisit une commande qui existe, au milieu de la table
SELECT commande_id AS cmd FROM lignes_commande
ORDER BY ligne_commande_id OFFSET 100000 LIMIT 1 \gset
\echo '=== Commande testée :' :cmd

\echo '=== AVANT l''index, mesure 1 (à froid)'
EXPLAIN (ANALYZE, BUFFERS) SELECT * FROM lignes_commande WHERE commande_id = :'cmd';
\echo '=== AVANT l''index, mesure 2'
EXPLAIN (ANALYZE, BUFFERS) SELECT * FROM lignes_commande WHERE commande_id = :'cmd';

CREATE INDEX idx_lignes_commande_commande ON lignes_commande (commande_id);
ANALYZE lignes_commande;

\echo '=== APRÈS l''index, mesure 1'
EXPLAIN (ANALYZE, BUFFERS) SELECT * FROM lignes_commande WHERE commande_id = :'cmd';
\echo '=== APRÈS l''index, mesure 2'
EXPLAIN (ANALYZE, BUFFERS) SELECT * FROM lignes_commande WHERE commande_id = :'cmd';

\echo '=== Taille de la table et de l''index'
SELECT pg_size_pretty(pg_relation_size('lignes_commande')) AS taille_table,
       pg_size_pretty(pg_relation_size('idx_lignes_commande_commande')) AS taille_index;

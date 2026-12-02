Produit flash : PRD0000009 (stock initial 2, remis à 1 avant chaque essai)
200 essais par variante, 2 acheteurs simultanés

variante                doubles ventes  ventes en trop   temps (s)
naif (autocommit)                  200             200         8.3
transaction seule                  200             200         8.6
update atomique                      0               0         5.0
select for update                    0               0         8.1

## Double vente : les 4 variantes expliquées

Situation : un produit n'a plus qu'une unité (PRD0000009, stock remis à 1
avant chaque essai). Deux acheteurs cliquent "acheter" au même instant.
200 essais par variante.

| Variante | Comment ça marche | Pourquoi ça réussit ou échoue |
|---|---|---|
| Naïf (autocommit) | 1) lire le stock 2) si stock >= 1, écrire stock - 1. Chaque ordre est validé tout de suite. | Les deux acheteurs lisent "1" avant que l'autre écrive : les deux achètent. |
| Transaction seule | Même logique en deux temps, mais "commande + paiement + stock" sont dans un bloc tout ou rien. | Le bloc garantit que tout passe ensemble, pas que deux acheteurs passent l'un après l'autre : les deux lisent encore "1". |
| Update atomique | Un seul ordre : "retire 1 SEULEMENT s'il en reste" (UPDATE ... WHERE stock >= 1). Si aucune ligne n'est modifiée, la commande est refusée. | C'est la base qui décide et met les deux ordres en file : le premier passe, le second trouve stock = 0. |
| Select for update | Le premier acheteur verrouille la ligne du produit. Le second attend, puis lit stock = 0. | Sûr aussi, mais plus lent : le second attend le premier. |

Résultats : naïf 200 doubles ventes, transaction seule 200,
update atomique 0 (5,0 s), select for update 0 (8,1 s).

## Décision

Update atomique. Aussi sûr que le verrou, plus rapide (pas d'attente), et le
code est plus simple : un seul ordre SQL au lieu de lire puis écrire.
Le CHECK (stock >= 0) reste en filet de sécurité, il ne suffit pas seul.
20000 lignes, médiane de 3 mesures
  boucle d'INSERT : 1.41 s
  COPY            : 0.01 s
  COPY est 103 fois plus rapide
100 commandes qui plantent entre la commande et le paiement

variante                commandes orphelines
sans transaction                         100
avec transaction                           0
100 commandes qui plantent entre la commande et le paiement

variante                commandes orphelines
sans transaction                         100
avec transaction                           0

## Index : avant/après sur le schéma volume (lignes_commande.commande_id)
```
SET
Timing is off.
NOTICE:  index "idx_lignes_commande_commande" does not exist, skipping
DROP INDEX
ANALYZE
=== Commande testée : CMD0041580
=== AVANT l'index, mesure 1 (à froid)
                                                  QUERY PLAN                                                  
--------------------------------------------------------------------------------------------------------------
 Seq Scan on lignes_commande  (cost=0.00..4809.46 rows=3 width=69) (actual time=7.779..14.800 rows=3 loops=1)
   Filter: (commande_id = 'CMD0041580'::text)
   Rows Removed by Filter: 192114
   Buffers: shared hit=2408
 Planning:
   Buffers: shared hit=18
 Planning Time: 0.163 ms
 Execution Time: 14.821 ms
(8 rows)

=== AVANT l'index, mesure 2
                                                  QUERY PLAN                                                   
---------------------------------------------------------------------------------------------------------------
 Seq Scan on lignes_commande  (cost=0.00..4809.46 rows=3 width=69) (actual time=13.079..21.791 rows=3 loops=1)
   Filter: (commande_id = 'CMD0041580'::text)
   Rows Removed by Filter: 192114
   Buffers: shared hit=2408
 Planning Time: 0.064 ms
 Execution Time: 21.811 ms
(6 rows)

CREATE INDEX
ANALYZE
=== APRÈS l'index, mesure 1
                                                                  QUERY PLAN                                                                   
-----------------------------------------------------------------------------------------------------------------------------------------------
 Index Scan using idx_lignes_commande_commande on lignes_commande  (cost=0.42..8.47 rows=3 width=69) (actual time=0.064..0.066 rows=3 loops=1)
   Index Cond: (commande_id = 'CMD0041580'::text)
   Buffers: shared hit=1 read=3
 Planning:
   Buffers: shared hit=32 read=1
 Planning Time: 0.295 ms
 Execution Time: 0.089 ms
(7 rows)

=== APRÈS l'index, mesure 2
                                                                  QUERY PLAN                                                                   
-----------------------------------------------------------------------------------------------------------------------------------------------
 Index Scan using idx_lignes_commande_commande on lignes_commande  (cost=0.42..8.47 rows=3 width=69) (actual time=0.026..0.029 rows=3 loops=1)
   Index Cond: (commande_id = 'CMD0041580'::text)
   Buffers: shared hit=4
 Planning Time: 0.097 ms
 Execution Time: 0.049 ms
(5 rows)

=== Taille de la table et de l'index
 taille_table | taille_index 
--------------+--------------
 19 MB        | 3824 kB
(1 row)

```

## Index MongoDB : produit le moins commenté (schéma volume, 4713 avis)
```
produit testé : PRD0000040 (23 avis sur 4713)
AVANT l'index : COLLSCAN | documents examinés = 4713 | renvoyés = 23
APRÈS l'index : IXSCAN | documents examinés = 23 | renvoyés = 23
```
Top 10 des vues, jours 2026-10-22 à 2026-10-28 (égalités : id croissant)
   1. Redis PRD0000020 (  53)   SQL PRD0000020 (  53)
   2. Redis PRD0000015 (  30)   SQL PRD0000015 (  30)
   3. Redis PRD0000034 (  25)   SQL PRD0000034 (  25)
   4. Redis PRD0000013 (  12)   SQL PRD0000013 (  12)
   5. Redis PRD0000004 (  11)   SQL PRD0000004 (  11)
   6. Redis PRD0000009 (  10)   SQL PRD0000009 (  10)
   7. Redis PRD0000037 (  10)   SQL PRD0000037 (  10)
   8. Redis PRD0000022 (   9)   SQL PRD0000022 (   9)
   9. Redis PRD0000014 (   6)   SQL PRD0000014 (   6)
  10. Redis PRD0000032 (   6)   SQL PRD0000032 (   6)
Redis et SQL identiques : True 

Cache-aside sur le schéma volume (latences en ms)
scénario             sans p50 sans p95 avec p50 avec p95 hit ratio
top produits (200)      41.38    54.69     0.18     0.43     99.5%
fiche produit (1000)     0.12     0.52     0.32     0.82     96.0%
Partition 2026-11-02 / schéma PostgreSQL volume

requête                                            postgres ms  duckdb ms  rapport  résultat
jointure + agrégation (CA par région)                    152.6       65.7     2.3x  identique (7ae224fe7e2f)
fenêtre (top 3 produits par catégorie)                    40.0       11.7     3.4x  DIFFÉRENT !
anti-jointure (commandes sans paiement réussi)            34.4       19.0     1.8x  identique (3d16ae6d3b16)

Note : la 1re course affichait DIFFÉRENT sur la fenêtre. Cause : tri des accents
(PostgreSQL range É avec E, DuckDB après Z). Mêmes 24 lignes, ordre différent.
Comparaison corrigée : empreinte du contenu trié en Python. Course refaite :
Partition 2026-11-02 / schéma PostgreSQL volume

requête                                            postgres ms  duckdb ms  rapport  résultat
jointure + agrégation (CA par région)                    113.7       62.2     1.8x  identique (7ae224fe7e2f)
fenêtre (top 3 produits par catégorie)                    39.8       11.2     3.5x  identique (9c24afdbb6f3)
anti-jointure (commandes sans paiement réussi)            34.0       22.5     1.5x  identique (3d16ae6d3b16)

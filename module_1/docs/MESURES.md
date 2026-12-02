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

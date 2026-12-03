# Décisions du module 1 : où vit chaque donnée de SenMarket

## 1. Matrice de placement

| Donnée | Forme | Accès dominant | Cohérence | Base retenue | Alternative rejetée | Si la base tombe |
|---|---|---|---|---|---|---|
| Clients, commandes, lignes | tableau régulier, liens entre tables | filtres, jointures, agrégations | stricte (argent) | PostgreSQL | MongoDB : pas de clés étrangères ni de transaction multi-tables | plus aucune commande |
| Stock | un entier par produit | lecture et décrément concurrents | stricte (une erreur coûte une vente perdue ou double) | PostgreSQL, UPDATE atomique | Redis : repart vide au redémarrage, deuxième version de la vérité | plus de vente |
| Paiements | tableau, référence de transaction UNIQUE | rapprochement avec les opérateurs | stricte | PostgreSQL | fichiers : rien n'empêche un paiement orphelin | plus de paiement |
| Fiche produit (attributs) | document de forme variable | lecture d'une fiche, filtre sur attributs | souple | MongoDB | PostgreSQL JSONB (voir section 5) | fiches illisibles, la vente continue |
| Prix catalogue, prix payé | entiers | lecture | stricte | PostgreSQL (prix payé = photographie historique) | copie dans MongoDB : deux vérités | idem commandes |
| Avis | note + commentaire, grandit sans limite | agrégation par produit | souple | PostgreSQL pour les notes, MongoDB pour le texte | avis embarqués dans la fiche : la fiche grossit sans limite | les avis ne s'affichent plus |
| Panier | petit objet par client | lecture/écriture par clé, très rapide | souple | Redis (Hash + TTL) | PostgreSQL : charge inutile pour une donnée éphémère | paniers perdus (voir section 4) |
| Session | jeton + durée de vie | lecture par clé | souple | Redis (non testé dans ce module) | | clients reconnectés |
| Classement de popularité | score par produit et par jour | lecture du top | souple | Redis (Sorted Set) | SQL à chaque affichage | reconstruit par rejeu de la navigation |
| Événements de navigation | flux de 400 442 lignes (partition volume) | écritures massives, analyse | souple | PostgreSQL à cette taille | Cassandra : non testée, non justifiée à 400 000 lignes | l'analyse s'arrête, la vente continue |
| Exports analytiques | fichiers Parquet | lecture de beaucoup de lignes | lecture seule | Parquet + DuckDB | exploration sur la production | rien ne s'arrête |

## 2. Trois mesures de mon travail

| Priorité | Mesure | Ce qu'elle appuie |
|---|---|---|
| PostgreSQL | Double vente : 200 sur 200 sans protection, **0** avec UPDATE atomique ; commandes orphelines : 100 sans transaction, **0** avec ; index : 21,8 ms -> 0,049 ms | le stock et l'argent vivent en base relationnelle, avec contraintes et transactions |
| Redis | cache de la requête lourde "top produits" : 41,38 ms -> 0,18 ms, hit ratio 99,5 % ; mais la fiche produit : 0,12 ms -> 0,32 ms (cache plus lent) | Redis devant les requêtes lourdes seulement |
| DuckDB | course sur 192 117 lignes : DuckDB de 1,5 à 3,5 fois plus rapide, résultats identiques (empreintes) | outil d'exploration, pas raison de changer de base |

## 3. Scénario CAP : coupure Dakar - second serveur

| Donnée | Choix pendant la coupure | Pourquoi |
|---|---|---|
| Stock | **cohérence** : on refuse la vente | deux ventes du dernier article coûtent de l'argent et un client déçu |
| Panier | **disponibilité** : on accepte, on réconcilie ensuite | un panier divergent se rattrape, un client bloqué est perdu |
| Avis | **disponibilité** | un avis visible en retard ne coûte rien |

## 4. Un scénario de panne par base

| Panne | Ce qui continue | Ce qui s'arrête | Ce que voit le client |
|---|---|---|---|
| Redis | tout, via PostgreSQL (prouvé : "base (cache indisponible)") | rien | des pages plus lentes (requête lourde : 0,18 ms -> 41 ms). Les paniers sont perdus : aucune persistance, redémarrage testé (5 clés -> 0). Parade : persistance AOF |
| MongoDB | commandes, stock, paiements | fiches détaillées et commentaires | des produits sans description |
| PostgreSQL | pages servies par le cache pendant 60 s | commandes, paiements, stock | impossible d'acheter : c'est la panne la plus grave |

## 5. L'avocat du diable : pourquoi ne pas tout mettre dans PostgreSQL ?

- **Redis : justifié par une mesure.** La page "top produits" passe de 41 ms à 0,18 ms. Mais pas devant tout : sur la fiche produit, le cache est plus lent.
- **MongoDB : pas justifié par une mesure.** À 40 produits, JSONB dans PostgreSQL suffirait. Ce que MongoDB apporte ici (35 produits sur 40 sans specs, validateur lisible, avis qui grossiront) est un confort de modélisation, pas un gain de performance prouvé. Honnêtement, je n'ajouterais pas cette base à cette taille.
- **DuckDB : outil d'analyse, pas de performance décisive.** 1,5 à 3,5 fois seulement. Son intérêt est de laisser l'analyste explorer sans serveur ni toucher à la production.
- Règle : chaque base ajoutée est une panne de plus à superviser, sauvegarder et sécuriser.

## 6. Ma réponse initiale sur le stock (chapitre 1)

(à compléter avec ta réponse)

## 7. Non fait, assumé

Cassandra, HBase, Neo4j (options) ; sessions Redis ; cache stampede ; mémoire pleine ; persistance AOF testée ; les 8 questions SQL de 2.3.

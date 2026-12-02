# Module 1 : notes de concepts

Fiches à relire avant la soutenance. Chaque concept : c'est quoi,
pourquoi, comment, exemple SenMarket, piège.

---

## Chapitre 0 : allumer l'atelier

### Base de données = un serveur
- **C'est quoi** : un programme qui tourne en permanence et attend des
  connexions, avec une adresse (hôte + port), un utilisateur, un mot de passe.
- **Pourquoi** : plusieurs programmes peuvent lire et écrire en même temps,
  ce qu'un fichier ne sait pas gérer.
- **Exemple SenMarket** : PostgreSQL 5432, MongoDB 27017, Redis 6379.

### Docker Compose et conteneurs
- **C'est quoi** : chaque base tourne dans une boîte isolée, déjà installée.
  Le fichier infra/docker-compose.yml décrit les trois boîtes.
- **Pourquoi** : rien à installer sur la machine, environnement identique pour
  tout le monde, destructible et recréable en une commande.
- **Comment** : `dc up -d --wait` (démarre et attend healthy), `dc ps` (état),
  `dc logs NOM` (journal), `dc down` (arrête).
- **Piège** : `dc` se lance depuis module_1/ (chemins relatifs).

### Volumes : où vivent les données
- **C'est quoi** : espace de stockage séparé du conteneur.
- **Règle** : `down` garde le volume (les tables survivent) ; `down -v`
  l'efface (tout est perdu).
- **Preuve faite** : table test_vie créée, présente après `down` puis `up`,
  absente après `down -v`.
- **Piège** : le mot de passe n'est lu qu'à la création du volume. Changer
  .env ensuite ne suffit pas : il faut `down -v` (ou ALTER USER).
  Vécu : "Authentication failed" sur MongoDB après avoir régénéré le .env.

### .env et .env.example
- **C'est quoi** : .env contient les vrais secrets (jamais commité) ;
  .env.example est le modèle sans valeurs (versionné).
- **Pourquoi** : un secret commité reste dans l'historique Git, même supprimé
  ensuite. Il faudrait alors changer le mot de passe.
- **Comment** : mots de passe générés par `openssl rand -hex 16`, `chmod 600`.

### Healthcheck : démarré n'est pas prêt
- **C'est quoi** : une petite question posée régulièrement à la base.
- **Règle** : `running` = le processus existe ; `healthy` = la base a répondu.
- **Preuve vécue** : un exec lancé juste après `up -d` a échoué (base en cours
  d'initialisation). Remède : `up -d --wait`.
- **Deux erreurs à ne pas confondre** :
  - "connection ... No such file or directory" : la base n'est pas prête ;
  - "relation does not exist" : la base répond, la table n'existe pas.

### Ports sur 127.0.0.1
- **Pourquoi** : la porte de la base ne s'ouvre que depuis la machine locale.
  Publiée sur toutes les interfaces, tout le réseau (Wi-Fi) pourrait la
  frapper.

### connexions.py : un seul point d'entrée
- **C'est quoi** : le seul fichier qui lit le .env. Il fournit
  connexion_postgres(), client_mongo(), client_redis().
- **Pourquoi** : un secret change = une ligne dans .env, rien d'autre.
  Un seul endroit à auditer.
- **Comment** : lit la config, se connecte avec un délai maximal (3 s),
  vérifie que le serveur répond, sinon lève ErreurConnexion.
- **Ping** : psycopg.connect() appelle le serveur tout de suite ; MongoClient
  et redis.Redis créent seulement l'objet, sans appeler personne. Sans ping,
  un mauvais mot de passe passerait inaperçu jusqu'au premier chargement.
- **Timeout** : sans délai maximal, un programme peut attendre indéfiniment un
  serveur éteint.
- **ErreurConnexion unique** : le code appelant n'a pas à connaître les erreurs
  de trois bibliothèques ; le message dit quel service et la cause probable.
- **Piège** : ne jamais mettre le mot de passe dans un message d'erreur (les
  messages finissent dans les logs et les captures d'écran). Le test
  test_mauvais_mot_de_passe le vérifie.

### Tests : réussite ET échec
- 7 tests : 3 réussites, 3 mauvais mots de passe, 1 variable absente.
- Un test d'erreur prouve que le code se comporte bien quand ça casse.

### Preuves du chapitre 0
- dc up -d --wait : trois services Healthy.
- Requêtes de vie : PostgreSQL 16.15, MongoDB {'ok': 1.0}, Redis True.
- pytest : 7 passed.
- Redis coupé : "ERREUR : Redis (localhost:6379) : serveur injoignable ...",
  code de retour 1.

---

## Chapitre 1 : enrichir les données

### Pourquoi enrichir
- Les données du module 0 testaient le nettoyage ; elles ne contiennent ni
  stock, ni attributs variables, ni commentaires, ni référence de transaction.
- Quatre fichiers fabriqués : stock.csv (PostgreSQL), catalogue.jsonl et
  avis_commentaires.csv (MongoDB), paiements_references.csv (PostgreSQL).
- Le script LIT data/processed/ et ÉCRIT dans module_1/bases_enriched/ :
  il ne modifie jamais data/.

### Reproductibilité
- **C'est quoi** : même date, mêmes paramètres, mêmes octets en sortie.
- **Pourquoi** : sans cela, deux exécutions donnent deux stocks différents et
  les mesures ne sont plus comparables.
- **Comment** : graine dérivée de SENMARKET_SEED et de la date (jamais l'heure
  courante, jamais hash() de Python), tris explicites avant écriture.
- **Preuve** : sha256 identiques sur deux exécutions (diff : "identique").
- **Piège** : l'ordre des tirages aléatoires fixe le résultat ; changer
  l'ordre des appels change tout.
- **À ne pas confondre** : reproductible (même résultat à chaque fois) n'est
  pas idempotent (relancer ne crée pas de doublon). Fiche complète au chap. 2.

### Empreinte sha256
- Signature d'un fichier calculée sur son contenu : un seul octet modifié
  change l'empreinte. Sert à prouver que deux fichiers sont identiques.

### Écriture atomique (fichier temporaire puis renommage)
- On écrit dans nom.tmp puis os.replace vers le nom final.
- Le fichier existe en entier ou pas du tout, jamais à moitié écrit.
- Tout est calculé en mémoire d'abord ; on écrit à la fin : une erreur en
  cours de route ne laisse rien de partiel (testé : partition inexistante).

### Produits flash et ruptures
- 3 produits avec stock de 1 à 5 et 2 ruptures (stock 0) créés exprès.
- Les flash servent à reproduire la double vente au chap. 2.4.
- Preuve : PRD0000009 (2), PRD0000018 (5), PRD0000022 (2) ; ruptures
  PRD0000024 et PRD0000033.

### Attributs variables du catalogue
- Un téléphone a de la RAM, un tissu a des couleurs, un sac de riz a un poids.
- Trois formes de fiche, dont un objet imbriqué (specs) et une liste
  (couleurs). C'est ce qui justifiera MongoDB (chap. 3).

### Référence de transaction
- Numéro de reçu de l'opérateur (WAV-, OM-, CB-), unique par paiement.
- Vide pour les espèces : pas d'opérateur, pas de reçu.
- **Pourquoi** : au module 3, elle permet de savoir si un paiement a déjà été
  importé (clé d'idempotence).
- **Piège à venir (chap. 2)** : UNIQUE accepte plusieurs NULL mais refuse
  deux textes vides. Au chargement, convertir '' en NULL.

### Preuves du chapitre 1
- 40 produits, 2 ruptures, 3 flash, 237 avis commentés, 3355 références.
- Deux exécutions : sha256 identiques.
- Partition 2099-01-01 : message clair, code 1, rien créé.
- pytest : 14 passed (7 connexions + 7 enrichissement).

---

## Chapitre 2.1 : modéliser (le schéma)

### Contraintes : la base refuse l'incohérence
- **C'est quoi** : des règles écrites dans la base (PRIMARY KEY, FOREIGN KEY,
  NOT NULL, UNIQUE, CHECK). Elles protègent tous les programmes, même ceux
  qu'on n'a pas encore écrits.
- **Pourquoi** : dans des fichiers, rien n'empêche un paiement de pointer vers
  une commande inexistante (le problème de Fatou).
- **Poser les contraintes AVANT de charger** : sinon on ne sait plus si les
  données sont bonnes ou si on a débranché l'alarme.
- **Preuve** : docs/CONTRAINTES.md (FK, CHECK, UNIQUE, NOT NULL, RESTRICT
  refusés avec les vrais messages PostgreSQL).

### ON DELETE RESTRICT
- Supprimer un client qui a des commandes est REFUSÉ : l'historique financier
  ne doit pas disparaître en silence. CASCADE serait le piège : un DELETE
  effacerait l'argent avec.

### Types : BIGINT pour l'argent
- Le franc CFA n'a pas de centimes : entier exact. FLOAT accumule des erreurs
  d'arrondi. DATE quand seul le jour compte, TIMESTAMPTZ quand l'instant compte.

### NULL contre texte vide (UNIQUE)
- NULL = "pas de valeur" : UNIQUE en accepte plusieurs (espèces sans reçu).
- '' est un texte : deux '' sont identiques, donc refusés (preuve 6 bis).
- Le chargeur convertit donc '' en NULL.

### Schémas (principal, volume)
- Un schéma est un dossier dans la base. Mêmes 8 tables dans deux schémas,
  sans mélange : les identifiants du générateur se répètent entre partitions.

## Chapitre 2.2 : charger (le chargeur)

### COPY
- Un seul flux de lignes vers PostgreSQL, au lieu d'un INSERT (donc d'un
  aller-retour) par ligne. Beaucoup plus rapide (mesure à faire :
  scripts/mesure_copy.py).

### Transaction et atomicité
- **C'est quoi** : un bloc d'opérations qui réussissent ou échouent ENSEMBLE
  (COMMIT / ROLLBACK).
- **Dans le chargeur** : TRUNCATE + COPY des 8 tables + vérification dans UNE
  transaction. Un plantage au milieu : tout est annulé, y compris le vidage.
- **Preuve** : test_atomicite_echec_au_milieu (panne simulée sur paiements,
  la base revient exactement à l'état d'avant).

### Idempotence
- **C'est quoi** : rejouer l'opération laisse le même résultat. Relancer le
  chargeur ne crée ni doublon ni erreur.
- **Pourquoi** : les relances arrivent toujours (panne, double clic, Airflow
  qui réessaie).
- **Comment** : TRUNCATE puis recharger TOUT dans la même transaction : on
  repart toujours de "tables vides", on arrive toujours à "contenu du Parquet".
  On remplace, on n'ajoute jamais.
- **Filet** : la clé primaire refuserait un doublon créé par un autre code.
- **Preuve** : deux chargements de suite, toujours 3333 clients (pas 6666).
- **Limite** : vider puis recharger devient coûteux à très grande taille
  (cent millions de lignes) et laisse une fenêtre de table vide pour les
  lecteurs. L'alternative est l'upsert (INSERT ... ON CONFLICT), vu au module 3.
- **À ne pas confondre** : reproductible (mêmes octets) n'est pas idempotent
  (relancer ne crée pas de doublon).

### Vérification avant COMMIT
- Comptes ET sommes de montants comparés au Parquet : un compte égal ne prouve
  pas que les valeurs sont fidèles. Un écart annule tout le chargement.

### Preuves 2.1 et 2.2
- Schéma principal : 8 tables. Chargement : 8 lignes ok (3333 clients, 20
  vendeurs, 40 produits, 3920 commandes, 9605 lignes, 3801 paiements,
  237 avis, 20078 événements), 0,6 s.
- Relance : mêmes comptes. pytest : 21 passed.

---

## Chapitre 2.4 : la double vente

### Le problème
- Un seul article en stock, deux clients achètent au même instant.
- Chacun lit "stock = 1", chacun écrit "stock = 0" : deux commandes, un article.
  C'est une condition de course (le résultat dépend de qui passe en premier).

### Ce qui ne suffit PAS
- Le CHECK (stock >= 0) : les deux écrivent 0, aucun ne descend sous zéro.
- Une transaction seule : elle règle "commande + paiement ensemble"
  (atomicité), pas "deux clients en même temps" (isolation).

### Les deux remèdes
- Mise à jour atomique : UPDATE produits SET stock = stock - 1 WHERE stock >= 1,
  puis vérifier qu'une ligne a été modifiée. La base fait la file d'attente.
- Verrou de ligne : SELECT ... FOR UPDATE. Le second acheteur attend le premier.

### Preuve (200 essais, 2 acheteurs, produit PRD0000009)
- naïf : 200 doubles ventes. Transaction seule : 200.
- Update atomique : 0 (5,0 s). Select for update : 0 (8,1 s).
- Choix : l'update atomique, aussi sûr et plus rapide, code plus simple.

---

## Chapitre 2.4 (suite) : l'atomicité

### Transaction et atomicité, simplement
- **Transaction** : un paquet d'opérations traité comme UNE seule. Soit tout est
  enregistré (COMMIT), soit rien (ROLLBACK). Rien n'est définitif avant la fin.
- **Atomicité** : la garantie "tout ou rien", jamais "à moitié".

### Le problème (Fatou)
- Une commande existe sans paiement : le programme a planté entre les deux.
- Sans transaction, chaque ordre est définitif dès qu'il est envoyé : la
  commande est déjà là quand ça plante.

### Preuve (100 commandes qui plantent exprès)
- Sans transaction : 100 commandes orphelines. Avec transaction : 0.

### Deux problèmes, deux outils
| Problème | Exemple | Outil |
|---|---|---|
| Atomicité : plusieurs écritures forment un tout | commande + paiement | transaction |
| Isolation : deux clients en même temps | le dernier téléphone | update atomique (ou verrou) |
- C'est pourquoi la transaction seule n'a pas réglé la double vente.

### Où c'est utilisé dans le projet
- charger_postgres.py : TRUNCATE + COPY des 8 tables dans une transaction.
- Une commande réelle : commande + ligne + paiement + décrément du stock
  dans UNE transaction, avec l'update atomique.

---

## Chapitre 2.5 : les index

### Principe
- Sans index : PostgreSQL lit toute la table (Seq Scan), comme feuilleter un
  livre entier. Avec index : accès direct aux lignes (Index Scan), comme
  l'index d'un livre.
- La clé primaire a un index automatique. La clé étrangère, NON : elle
  garantit seulement que le parent existe.

### Preuve (schéma volume, 192117 lignes de commande)
- Requête : les lignes de la commande CMD0041580 (3 lignes).
- Avant : Seq Scan, 192114 lignes lues puis jetées, 2408 pages, 21,8 ms.
- Après : Index Scan, 4 pages, 0,049 ms (environ 400 fois plus rapide).
- Même résultat (3 lignes) : seul le chemin change.

### Lire un plan avec EXPLAIN (ANALYZE, BUFFERS)
- ANALYZE exécute vraiment la requête et mesure.
- Chercher : le type de balayage, Rows Removed by Filter (lignes lues pour
  rien), Buffers (pages lues), Execution Time.
- Répéter la mesure : la première est à froid et les temps varient.

### Le coût d'un index
- Occupe de la place (3,8 MB pour 19 MB de table, environ 20 %).
- Ralentit les écritures : mis à jour à chaque insertion.
- Règle : indexer seulement une requête fréquente et lente, prouvée par la mesure.

### Pièges
- Mesurer sur la petite partition : la différence est invisible.
- Oublier ANALYZE après un chargement : le planificateur se trompe.
- Sur une petite table, le planificateur ignore souvent l'index, et il a raison.

---

## Récapitulatif PostgreSQL (chapitre 2)

| Temps | Problème réel | Solution | Preuve |
|---|---|---|---|
| Modéliser | Paiements vers des commandes inexistantes | 8 tables, clés, contraintes, RESTRICT | CONTRAINTES.md : 8 refus |
| Charger | Relances sans doublon, rien à moitié | COPY + TRUNCATE en transaction + vérification | 8 tables ok, relance : 3333 clients |
| Double vente | Deux clients, un dernier article | UPDATE atomique (WHERE stock >= 1) | 200 doubles ventes -> 0 |
| Atomicité | Commande sans paiement après plantage | Transaction | 100 orphelines -> 0 |
| Index | Requête lente | Index sur lignes_commande.commande_id | 21,8 ms -> 0,049 ms |

### Les 6 idées à défendre
1. Les contraintes protègent tous les programmes ; on les pose avant de charger.
2. Idempotence : relancer ne crée pas de doublon (vider puis recharger).
3. Atomicité : un paquet d'opérations réussit ou échoue en entier.
4. Isolation : deux clients simultanés ; update atomique ou verrou.
5. COPY : un seul flux au lieu d'un voyage par ligne.
6. Index : lectures plus rapides, écritures plus lentes, place disque.

### Non fait (à reprendre si le temps le permet)
- 2.3 : les 8 questions SQL (jointures, fenêtres, anti-jointure).
- Bonus : deadlock, contre-exemples d'index, niveaux d'isolation.
- Décision "où vit le stock" : à écrire dans la fiche finale (chap. 6).

---

## Chapitre 3 : MongoDB (chargement et validateur)

### Document, collection, embarquer ou référencer
- Document = une fiche JSON de forme libre. Collection = un ensemble de
  documents (équivalent d'une table).
- Pourquoi MongoDB ici : un téléphone a de la RAM, un tissu des couleurs, un
  sac de riz un poids. En tables : des dizaines de colonnes presque vides.
- Embarquer ce qui se lit toujours avec la fiche et reste petit (attributs).
  Référencer ce qui grandit sans limite (avis, rattachés par produit_id).
- Le stock et le prix payé restent dans PostgreSQL : les copier créerait deux
  vérités qui divergent.

### Idempotence du chargeur Mongo
- Chargement dans une collection temporaire, vérification (comptes, somme des
  notes), puis rename(dropTarget=True) : remplacement d'un seul coup.
- Un plantage avant le renommage laisse l'ancienne collection intacte.
- Preuve : deux chargements, toujours 40 produits et 237 avis, pas de _tmp.

### Validateur $jsonSchema
- MongoDB accepte tout par défaut. Le validateur joue le rôle des CHECK de
  PostgreSQL : il refuse un document mal formé.
- "Sans schéma" ne veut pas dire "sans règles".
- Posé sur la collection temporaire : il suit le renommage.

### Preuve : la dérive de schéma
- Sans validateur : produit B avec ram_go = "8 Go" (texte). La requête
  "RAM > 4" ne renvoie que A. B disparaît SANS erreur : un texte ne se
  compare pas à un nombre. Résultat faux et muet (le pire cas).
- Avec validateur : "Document failed validation", propertyName ram_go,
  consideredValue '8 Go', type string. Même refus pour une note de 7
  (maximum 5).
- Les collections n'ont pas bougé : 40 produits, 237 avis.

---

## Chapitre 3 (suite) : requêtes, contrôle croisé, index MongoDB

### Requêtes
- Attributs imbriqués : "attributs.specs.ram_go" se lit directement.
- $exists : 35 produits sur 40 sans specs. Normal : un sac de riz n'a pas de RAM.
  En relationnel, ces produits auraient des colonnes vides.
- Agrégation : $group (calculer) puis $match (filtrer) puis $sort. Note moyenne
  avec au moins 5 avis : PRD0000002 en tête (4,6 sur 5 avis).
- $lookup (jointure dans Mongo) et deux requêtes depuis le code donnent le même
  résultat. $lookup est un signe qu'on modélise peut-être "comme en relationnel".

### Contrôle croisé MongoDB contre PostgreSQL
- Même moyenne par produit calculée dans les deux bases : 36 produits, 0 écart.
- Pourquoi : une erreur dans un pipeline d'agrégation est facile à rater ;
  le recoupement est le filet.

### Index MongoDB
- Sans index : COLLSCAN (toute la collection). Avec : IXSCAN.
- Un index sert quand on cherche PEU de documents parmi beaucoup. Mon premier
  test sur le produit le plus commenté (1109 avis sur 4713, 23 %) ne montrait
  presque aucun gain : mauvais choix de test. Mesure correcte : voir MESURES.md
  (produit le moins commenté).
- Preuve = documents examinés (comme Rows Removed by Filter en PostgreSQL).
- Piège : l'index disparaît si le chargeur remplace la collection.

### Décision MongoDB (honnête)
- À 40 produits, JSONB dans PostgreSQL suffirait. MongoDB apporte : fiches qui
  varient (35/40 sans specs), validateur lisible, avis qui grossiront.
  Ce n'est pas une preuve de performance : à écrire tel quel dans la fiche.
- Défaut de réalisme connu : les attributs suivent la catégorie (les écouteurs
  de "Téléphonie" ont de la RAM), pas le type de produit.
- Ajouter "origine" aux produits alimentaires : MongoDB = un updateMany, rien à
  migrer. PostgreSQL = ALTER TABLE ADD COLUMN (vide pour les autres produits).

---

## Chapitre 4 : Redis

### Principe
- Clé-valeur en mémoire : réponses en fraction de milliseconde.
- Contrepartie : mémoire limitée, et un redémarrage vide tout (ici : aucune
  sauvegarde disque, volontairement).
- Règle : Redis ne détient JAMAIS la seule copie d'une donnée qu'on ne sait pas
  reconstruire. Le stock n'y est donc pas.

### Trois usages, trois structures
- Panier : un Hash par client. HINCRBY est atomique : deux ajouts simultanés ne
  perdent rien (lire-ajouter-écrire en perdrait). Expiration (TTL) 7 jours,
  renouvelée à chaque action : un panier abandonné disparaît seul.
- Classement : un Sorted Set par jour. Top 10 sur 7 jours = somme des scores.
  Redis ne garantit pas l'ordre des égalités : on le fixe nous-mêmes (score
  décroissant, puis produit_id croissant), comme dans le SQL.
- Cache-aside : je regarde Redis ; si absent, je demande à PostgreSQL, je range
  avec un TTL (60 s), puis je réponds. Si Redis tombe, l'application continue.

### Preuves
- Classement : top 10 Redis = top 10 SQL (True), égalités comprises.
- Cache sur la requête lourde "top produits" : p50 41,38 ms -> 0,18 ms,
  p95 54,69 -> 0,43 ms, hit ratio 99,5 %.
- Cache sur la fiche produit (requête déjà rapide) : p50 0,12 ms -> 0,32 ms.
  Le cache est PLUS LENT : aller-retour Redis + décodage JSON, et 4 % des
  demandes passent quand même par PostgreSQL.
- Leçon : un cache est rentable pour une requête lourde, pas pour une requête
  déjà rapide. On ne met pas Redis devant tout.
- Panne douce : Redis arrêté, "base (cache indisponible)", résultats servis par
  PostgreSQL (plus lent, mais le client est servi).
- Redémarrage : 5 paniers avant, 0 après.

### Panier perdu au redémarrage : décision à défendre
- Cache et classement se reconstruisent (PostgreSQL, rejeu de la navigation).
- Le panier, lui, est perdu et non reconstructible. Parade : persistance AOF,
  au prix d'un peu de vitesse. Pour un cache pur : pas de persistance.

### Pourquoi pas le stock dans Redis
- Après un redémarrage il serait vide ou faux : on vendrait à l'aveugle.
- Deux versions du stock (Redis et PostgreSQL) divergeraient à la première vente.

### Non fait (à reprendre si le temps le permet)
- Sessions (jeton, expiration glissante), invalidation du cache quand le prix
  change, cache stampede, mémoire pleine (volatile-lru contre allkeys-lru),
  persistance AOF testée, réservation éclair.

---

## Chapitre 5 : DuckDB

### Principe
- Moteur SQL embarqué (une bibliothèque, pas de serveur ni de mot de passe) qui
  lit les Parquet directement, sans copie.
- OLTP (PostgreSQL) : beaucoup de petites écritures. OLAP (DuckDB) : peu de
  requêtes qui lisent beaucoup de lignes.
- Colonnaire : pour sum(montant_xof), il ne lit que cette colonne.

### Course PostgreSQL contre DuckDB (partition volume, 192117 lignes)
- Même texte SQL dans les deux moteurs (vues DuckDB sur les Parquet).
- Résultats comparés par empreinte (sha256 du contenu), pas à l'oeil.
- DuckDB plus rapide, mais de 2 à 3 fois seulement (chiffres exacts :
  MESURES.md). À cette taille PostgreSQL s'en sort bien, avec l'index du
  chap. 2.5. L'écart grandit avec le volume, pas à 200 000 lignes.
- Conclusion honnête : DuckDB ne justifie pas, à lui seul, de changer d'outil
  ici. Son intérêt : l'analyste explore sans serveur et sans toucher à la
  production.

### Le piège rencontré : comparer l'ordre au lieu du contenu
- La fenêtre affichait DIFFÉRENT : mêmes 24 lignes, ordre différent.
- Cause : tri des accents. PostgreSQL range "É" avec "E" (selon la langue),
  DuckDB octet par octet ("É" après "Z"). "Électroménager" 3e contre dernier.
- Correction : l'empreinte trie les lignes en Python. On compare le contenu,
  pas un détail que chaque moteur fait à sa façon.
- Leçon : un résultat qui diffère n'est pas forcément un bug de données ;
  on diagnostique (mêmes lignes ? même ordre ?) avant de conclure.

### Un seul écrivain
- Un second processus qui ouvre le même fichier DuckDB en écriture est refusé :
  "Could not set lock on file ... Conflicting lock is held".
- Donc DuckDB n'enregistre pas les commandes (plusieurs acheteurs écrivent en
  même temps). C'est un outil d'analyse en lecture.

### Non fait (à reprendre si le temps le permet)
- Retrouver les règles de rejet du module 0 en SQL sur les CSV bruts, export
  d'un résultat en Parquet, extension postgres de DuckDB (compte en lecture
  seule).

---

## Chapitre 6 : choisir une base (fiche de décision)

### Les 4 questions par donnée
1. Quelle forme ? 2. Quel accès ? 3. Quelle cohérence (une erreur coûte-t-elle
   de l'argent ?) 4. Quelle panne (que voit le client ?)

### Théorème CAP, simplement
- Coupure réseau entre deux serveurs : refuser (cohérence, on perd la
  disponibilité) ou accepter et réconcilier (disponibilité, on risque deux
  ventes du dernier article). Impossible d'avoir les deux pendant la coupure.
- Ce n'est pas un menu : le choix se fait par type de donnée.
- Stock : cohérence. Panier : disponibilité. Avis : disponibilité.

### Règle d'or
- Chaque base ajoutée est une panne de plus à superviser, sauvegarder,
  sécuriser. On n'ajoute une base que si on peut nommer ce que PostgreSQL ne
  ferait pas assez bien, avec une mesure.
- Verdict honnête : Redis justifié (41 ms -> 0,18 ms sur la requête lourde).
  MongoDB non prouvé à 40 produits (JSONB suffirait). DuckDB : outil
  d'exploration, 1,5 à 3,5 fois plus rapide seulement.

### Fiche complète : docs/DECISIONS_MODULE1.md

---
## Module 1 terminé

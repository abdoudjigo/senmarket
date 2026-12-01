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

## Fiches à venir
- Chapitre 1 : enrichissement reproductible (graine stable, sha256).
- Chapitre 2 : contraintes, COPY, **idempotence**, atomicité, transactions,
  concurrence, index et EXPLAIN.
- Chapitre 3 : documents, validateur, embarquer ou référencer.
- Chapitre 4 : TTL, cache-aside, persistance, éviction.
- Chapitre 5 : OLTP contre OLAP, DuckDB.
- Chapitre 6 : théorème CAP, matrice de placement.

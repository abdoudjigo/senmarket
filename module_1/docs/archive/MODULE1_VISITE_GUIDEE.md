# Module 1 : visite guidée (stations 3 à 7)

Méthode : une station à la fois. Tu lances les commandes, tu regardes,
tu réponds aux questions avec tes mots, puis tu passes à la suivante.
Stations 1 et 2 (allumer, architecture, données) : déjà faites.

Raccourci pour interroger PostgreSQL (à coller UNE fois dans le terminal,
valable pour la séance) :

    pg() { dc exec postgres sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB -c "$0"' "$1"; }

Test : pg "SELECT count(*) FROM principal.clients"   (attendu : 3333)

---------------------------------------------------------------------
## Station 3 : PostgreSQL, les règles et le chargement
---------------------------------------------------------------------
Histoire : dans des fichiers, rien n'empêche un paiement de pointer vers une
commande inexistante. PostgreSQL l'interdit par sa structure (clés,
contraintes). Le chargeur met les données dedans sans doublon et sans rien
laisser à moitié.

Commandes pour VOIR :

    pg "\dt principal.*"                       # les 8 tables
    pg "\d principal.paiements"                # colonnes, clés, CHECK, UNIQUE, FK
    grep -E "^(---|ERROR)" docs/CONTRAINTES.md # les refus prouvés
    pg "SELECT methode_paiement, count(*) AS nb, count(reference_transaction) AS avec_ref FROM principal.paiements GROUP BY 1 ORDER BY 1"
    pg "SELECT produit_id, stock FROM principal.produits WHERE stock <= 5 ORDER BY stock"

Idempotence, en direct :

    PYTHONPATH=src python -m senmarket_bases.charger_postgres --run-date 2026-10-29 --schema principal
    pg "SELECT count(*) FROM principal.clients"

Questions :
1. Pourquoi poser les contraintes AVANT de charger les données ?
2. Qu'est-ce qui rend le chargeur idempotent ? (cherche : TRUNCATE, transaction)
3. Pourquoi les espèces ont-elles NULL et pas un texte vide, dans la colonne UNIQUE ?

---------------------------------------------------------------------
## Station 4 : protéger (double vente et atomicité)
---------------------------------------------------------------------
Histoire : un seul article en stock, deux clients cliquent en même temps.
Chacun lit "1", chacun écrit "0" : deux commandes. Et si le programme plante
entre la commande et le paiement, il reste une commande orpheline.
Deux problèmes, deux outils : isolation (update atomique) et atomicité
(transaction).

Commandes pour VOIR :

    PYTHONPATH=src python scripts/experience_double_vente.py --schema principal
    PYTHONPATH=src python scripts/experience_atomicite.py --schema principal
    grep -n "stock = stock - 1" scripts/experience_double_vente.py   # la ligne qui répare
    pg "SELECT produit_id, stock FROM principal.produits WHERE produit_id = 'PRD0000009'"
    pg "SELECT count(*) FROM principal.commandes WHERE commande_id LIKE 'EXP-%' OR commande_id LIKE 'ATO-%'"

Les deux dernières commandes prouvent que les expériences ont tout nettoyé :
le stock est revenu à sa valeur d'origine (2), zéro commande d'expérience.

Attendu : double vente 200, 200, 0, 0 ; atomicité 100 puis 0.

Questions :
1. Pourquoi la transaction seule n'empêche-t-elle pas la double vente ?
2. Que fait "UPDATE ... SET stock = stock - 1 WHERE stock >= 1", et comment la
   base sait-elle que la vente est refusée ?
3. Atomicité : que fait une transaction quand le programme plante au milieu ?

---------------------------------------------------------------------
## Station 5 : accélérer (un index)
---------------------------------------------------------------------
Histoire : sans index, PostgreSQL lit toute la table pour trouver 3 lignes,
comme feuilleter un livre entier. Avec un index, il va droit à la page.
L'index ne se voit que sur le gros jeu (schéma volume, 192 117 lignes).

Commande pour VOIR (filtre la sortie sur l'essentiel) :

    dc exec -T postgres sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB -v ON_ERROR_STOP=1 -v schema=volume' < sql/20_index.sql 2>&1 | grep -E "===|Seq Scan|Index Scan|Rows Removed|Execution Time|taille"

Attendu : "Seq Scan ... Rows Removed by Filter: 192114 ... ~20 ms" avant,
"Index Scan ... ~0,05 ms" après.

Questions :
1. Que veut dire "Rows Removed by Filter: 192114" ?
2. Pourquoi PostgreSQL n'avait-il pas d'index sur commande_id, alors que c'est
   une clé étrangère ?
3. Pourquoi ne pas mettre un index sur toutes les colonnes ?

---------------------------------------------------------------------
## Station 6 : MongoDB, Redis, DuckDB (un rôle chacun)
---------------------------------------------------------------------
Histoire :
- MongoDB : fiches produit de forme variable (un téléphone a de la RAM, un sac
  de riz non) et un validateur qui refuse les documents mal formés.
- Redis : vitesse (panier, classement, cache), mais il repart vide.
- DuckDB : lit les Parquet pour analyser, sans serveur ni risque pour la prod.

Commandes pour VOIR MongoDB :

    dc exec -T mongo sh -c 'mongosh -u $MONGO_INITDB_ROOT_USERNAME -p $MONGO_INITDB_ROOT_PASSWORD --authenticationDatabase admin --quiet' << 'EOF'
    db = db.getSiblingDB("senmarket_principal")
    db.getCollectionNames()
    db.produits.findOne({produit_id: "PRD0000001"})
    db.produits.countDocuments({"attributs.specs": {$exists: false}})
    db.avis.insertOne({avis_id: "X", produit_id: "P", note: 7, commentaire: "x"})
    EOF
    PYTHONPATH=src python scripts/controle_croise_avis.py

Attendu : la fiche avec specs imbriqué ; 35 produits sans specs ; l'insertion
refusée (Document failed validation) ; "écarts : 0" au contrôle croisé.

Commandes pour VOIR Redis :

    PYTHONPATH=src python scripts/experience_redis.py
    dc restart redis && dc up -d --wait
    PYTHONPATH=src python -c "from senmarket_bases.connexions import client_redis; print('clés :', client_redis().dbsize())"

Attendu : top 10 Redis = SQL ; cache 41 ms -> 0,18 ms sur la requête lourde,
mais plus lent sur la fiche produit ; après redémarrage, 0 clé.

Commandes pour VOIR DuckDB :

    PYTHONPATH=src python scripts/experience_duckdb.py

Attendu : trois lignes "identique", DuckDB 1,5 à 3,5 fois plus rapide.

Questions :
1. Pourquoi le stock n'est-il ni dans MongoDB ni dans Redis ?
2. Dans quel cas le cache Redis est-il rentable, et dans quel cas non ?
3. Pourquoi DuckDB ne remplace-t-il pas PostgreSQL pour les commandes ?
4. Honnêtement : MongoDB se justifie-t-il à 40 produits ? (voir DECISIONS)

---------------------------------------------------------------------
## Station 7 : la fiche de décision et le jury
---------------------------------------------------------------------
Histoire : défendre, c'est dire où vit chaque donnée, pourquoi, avec une
mesure, et ce qui se passe si la base tombe.

Commandes pour VOIR :

    cat docs/DECISIONS_MODULE1.md
    python -m pytest -q                       # 27 passed
    git log --oneline | head -15              # un commit par chapitre

Le jury blanc : réponds SANS regarder, puis vérifie avec la commande.
  1. Relance ton chargeur deux fois : pas de doublon.
  2. Provoque une double vente, puis montre qu'elle n'a plus lieu.
  3. Montre un plan avant/après un index et dis ce que je lis de différent.
  4. Coupe Redis : que voit le client ?
  5. Pourquoi cet attribut est dans MongoDB et pas dans une colonne PostgreSQL ?
  6. Que se passe-t-il si je supprime un client qui a des commandes ?
  7. Ton top 10 Redis et ton top 10 SQL diffèrent ? Pourquoi (les égalités) ?
  8. Refais cette requête en DuckDB et prouve que c'est pareil.

Reste à compléter : section 6 de DECISIONS_MODULE1.md (ta réponse sur
"où vit le stock", ce que tu pensais au départ et maintenant).

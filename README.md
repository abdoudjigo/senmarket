# SenMarket

SenMarket est une marketplace sénégalaise imaginaire. On y vend des téléphones, des tissus, du riz,
de l'électroménager. Les clients paient avec Wave ou Orange Money, laissent des avis, naviguent sur
le site.

Ce dépôt est mon projet fil rouge du parcours Data Engineering & Ops (Sonatel Académie,
Orange Digital Center, Dakar). Je construis les données de SenMarket étape par étape : d'abord des
fichiers propres, puis des bases de données, et plus tard le traitement de gros volumes,
l'automatisation et le déploiement dans le cloud.

Les données sont inventées. Les montants sont en francs CFA.

## Où en est le projet

| Module | Sujet | État |
|---|---|---|
| 0 | Créer les données de SenMarket et les nettoyer | Terminé |
| 1 | Ranger chaque donnée dans la bonne base (PostgreSQL, MongoDB, Redis) | Terminé |
| 2 | Traiter de gros volumes avec Spark | À venir |
| 3 | Faire arriver les données automatiquement | À venir |
| 4 | Construire des tables fiables pour l'analyse | À venir |
| 5 | Faire tourner le tout sans intervention (Airflow) | À venir |
| 6 | Exploiter les données sur une plateforme cloud | À venir |
| 7 | Mettre le projet dans des conteneurs (Docker, Kubernetes) | À venir |
| 8 | Tester et livrer automatiquement à chaque modification | À venir |
| 9 | Installer SenMarket sur AWS | À venir |
| 10 | Surveiller, réparer, présenter le projet | À venir |

## Comment le dépôt est organisé

    senmarket/
    ├── module_0/    création et nettoyage des données
    ├── module_1/    les bases de données
    ├── docs/        la description des 8 tables
    └── data/        les données produites (pas envoyées sur GitHub)

Chaque module se lit avec un seul fichier, son `GUIDE.md`. On y trouve ce que fait le module,
comment les fichiers s'enchaînent, les commandes pour le lancer et ce qu'on doit voir s'afficher.

- [Module 0 : créer et nettoyer les données](module_0/GUIDE.md)
- [Module 1 : les bases de données](module_1/GUIDE.md)
- [Les 8 tables de SenMarket](docs/CONTRAT_DONNEES.md)

## Lancer le projet

Il faut Linux (ou macOS / WSL), Python 3.12 et Git. Docker est nécessaire à partir du module 1.

    git clone https://github.com/abdoudjigo/senmarket.git
    cd senmarket
    python3.12 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt

Ensuite, commencer par le guide du module 0 : le module 1 utilise les données qu'il produit.

# SenMarket — Du premier script à la plateforme de données en production

![Parcours](https://img.shields.io/badge/parcours-Data%20Engineering%20%26%20Ops-blue)
![Avancement](https://img.shields.io/badge/modules%20termin%C3%A9s-2%20sur%2011-green)
![Données](https://img.shields.io/badge/donn%C3%A9es-synth%C3%A9tiques-lightgrey)

SenMarket est une marketplace sénégalaise fictive : clients, vendeurs, produits, commandes,
paiements Wave et Orange Money, avis, navigation.

C'est un seul projet, construit module après module. Chaque module repart de ce que le précédent
a produit, jusqu'à une plateforme de données complète : alimentée, transformée, testée,
automatisée, déployée et surveillée.

Projet réalisé dans le cadre du parcours Data Engineering & Ops, Sonatel Académie / Orange Digital Center, Dakar.
*Données entièrement synthétiques, montants en francs CFA (XOF).*

---

## Sommaire

1. [Le but](#1-le-but)
2. [La plateforme visée](#2-la-plateforme-visée)
3. [Le parcours en 5 phases](#3-le-parcours-en-5-phases)
4. [Les 11 modules](#4-les-11-modules)
5. [La méthode, module par module](#5-la-méthode-module-par-module)
6. [Les outils](#6-les-outils)
7. [Organisation du dépôt](#7-organisation-du-dépôt)
8. [Démarrer](#8-démarrer)

---

## 1. Le but

Savoir construire une plateforme de données, puis la tester, la casser, la réparer et défendre chaque choix.

| Savoir | Concrètement |
|---|---|
| Construire | De la génération des données jusqu'aux tables d'analyse |
| Tester | Des tests qui bloquent le pipeline quand les données sont fausses |
| Déployer | Conteneurs, livraison automatique, infrastructure décrite en code |
| Superviser | Indicateurs, tableaux de bord, alertes |
| Diagnostiquer | Lire les journaux, trouver la cause d'une panne, rejouer sans doublon |
| Justifier | Expliquer pourquoi tel outil, avec une mesure à l'appui |

Le parcours se termine par une soutenance en direct : un événement traverse la plateforme,
on affiche le tableau de bord, on provoque une panne et on la répare.

---

## 2. La plateforme visée

Ce que SenMarket doit devenir à la fin du parcours. Les données vont de gauche à droite.

```mermaid
flowchart LR
    subgraph SRC["Sources"]
        G["Générateur"]
        API["API paiements"]
        EVT["Navigation"]
    end

    subgraph ING["Ingestion"]
        PY["Python"]
        DLT["dlt / Airbyte"]
        KAF["Kafka"]
    end

    subgraph STO["Bases"]
        PG[("PostgreSQL")]
        MG[("MongoDB")]
        RD[("Redis")]
    end

    subgraph LAKE["Lakehouse"]
        BR["Bronze<br/>brut"]
        SI["Silver<br/>nettoyé"]
        GO["Gold<br/>prêt à analyser"]
    end

    G --> PY --> PG
    G --> MG
    API --> DLT --> BR
    EVT --> KAF --> BR
    KAF --> RD
    PG --> BR
    MG --> BR
    BR -->|Spark| SI -->|dbt| GO --> BI["Analyses<br/>et indicateurs"]

    classDef fait fill:#d4edda,stroke:#28a745,color:#155724
    class G,PY,PG,MG,RD fait
```

En vert : ce qui est déjà construit (modules 0 et 1).

Autour de cette chaîne, tout ce qui la rend fiable en production :

```mermaid
flowchart LR
    CODE["Code<br/>Git, GitHub"] --> CI["Tests automatiques<br/>GitHub Actions"]
    CI --> RUN["Exécution<br/>Docker, Kubernetes"]
    IAC["Infrastructure<br/>Terraform"] --> CLOUD["Cloud<br/>AWS"]
    RUN --> CLOUD --> OBS["Surveillance<br/>Prometheus, Grafana"]
    ORCH["Orchestration<br/>Airflow"] --> RUN
```

---

## 3. Le parcours en 5 phases

On n'automatise que ce qu'on comprend déjà : les modules suivent l'ordre où un vrai projet de données se construit.

```mermaid
flowchart LR
    P1["1 · Fondations<br/>modules 0, 1"] --> P2["2 · Traiter<br/>modules 2, 3, 4"]
    P2 --> P3["3 · Automatiser<br/>modules 5, 6"]
    P3 --> P4["4 · Industrialiser<br/>modules 7, 8, 9"]
    P4 --> P5["5 · Fiabiliser<br/>module 10"]

    classDef fait fill:#d4edda,stroke:#28a745,color:#155724
    class P1 fait
```

| Phase | Pourquoi à ce moment-là |
|---|---|
| Fondations | Avant tout, savoir produire des données propres et les ranger au bon endroit |
| Traiter | Traiter de gros volumes, les faire arriver, puis les transformer en tables fiables |
| Automatiser | Faire tourner le pipeline seul, puis l'exploiter sur une plateforme cloud |
| Industrialiser | Tout rendre reproductible, testé et déployable |
| Fiabiliser | Surveiller, réparer, gouverner : le quotidien quand le pipeline tourne pour de bon |

---

## 4. Les 11 modules

```mermaid
flowchart TB
    M0["0 · Données<br/>générer, nettoyer"] --> M1["1 · Bases<br/>PostgreSQL, MongoDB, Redis"]
    M1 --> M2["2 · Big Data<br/>Spark"]
    M1 --> M3["3 · Ingestion<br/>API, Kafka"]
    M2 --> M3
    M3 --> M4["4 · Lakehouse<br/>dbt"]
    M4 --> M5["5 · Orchestration<br/>Airflow"]
    M4 --> M6["6 · Plateforme cloud"]
    M5 --> M7["7 · Docker, Kubernetes"]
    M7 --> M8["8 · CI/CD"]
    M8 --> M9["9 · AWS, Terraform"]
    M6 --> M9
    M9 --> M10["10 · Production<br/>et soutenance"]

    classDef fait fill:#d4edda,stroke:#28a745,color:#155724
    class M0,M1 fait
```

| # | Module | Ce que SenMarket y gagne | État |
|---|---|---|---|
| 0 | Socle : Python, données, shell | Des données réalistes, sales puis nettoyées | Terminé · [guide](module_0/GUIDE.md) |
| 1 | Bases de données | Chaque donnée dans la bonne base | Terminé · [guide](module_1/GUIDE.md) |
| 2 | Big Data | Des millions de lignes traitées avec Spark | À venir |
| 3 | Ingestion | Toutes les sources branchées, par lots et en continu | À venir |
| 4 | Lakehouse | Des tables Bronze, Silver, Gold fiables | À venir |
| 5 | Orchestration | Le pipeline tourne tout seul | À venir |
| 6 | Plateforme cloud | Les données exploitées sur une plateforme | À venir |
| 7 | Docker et Kubernetes | Tout tourne dans des conteneurs | À venir |
| 8 | Git et CI/CD | Chaque modification testée et livrée | À venir |
| 9 | Cloud et Terraform | SenMarket sur AWS, décrit par du code | À venir |
| 10 | Production | Surveillance, incidents, soutenance | À venir |

---

## 5. La méthode, module par module

Chaque module suit la même boucle :

```mermaid
flowchart LR
    A["Construire"] --> B["Casser et mesurer"]
    B --> C["Justifier le choix"]
    C --> D["Livrer<br/>code + guide"]
    D -->|module suivant| A
```

Chaque module livre un `GUIDE.md` : ce qu'il fait, comment ses fichiers s'enchaînent,
les commandes pour le lancer et ce qu'on doit voir s'afficher.

---

## 6. Les outils

| Famille | Outils principaux | En option |
|---|---|---|
| Langages | Python (Pandas), SQL | Polars, PyArrow |
| Bases de données | PostgreSQL, MongoDB, Redis | DuckDB, Cassandra, Neo4j |
| Big Data | Spark, PySpark | Hive, Structured Streaming |
| Ingestion | Python, dlt ou Airbyte, Kafka | NiFi, Debezium |
| Stockage | Parquet, Bronze / Silver / Gold | Iceberg, Delta Lake, MinIO |
| Transformation et qualité | dbt, Great Expectations | Soda |
| Orchestration | Airflow | |
| Plateforme Data | Databricks | Snowflake, BigQuery |
| Conteneurs | Docker, Kubernetes | Helm |
| Livraison | Git, GitHub Actions | GitLab CI |
| Cloud | AWS, Terraform | Azure, Google Cloud |
| Surveillance | Prometheus, Grafana | Loki, OpenMetadata |

---

## 7. Organisation du dépôt

```
senmarket/
├── README.md
├── requirements.txt
├── docs/
│   └── CONTRAT_DONNEES.md    les 8 tables de SenMarket
├── module_0/                 générer et nettoyer les données   → GUIDE.md
├── module_1/                 les bases de données              → GUIDE.md
└── data/                     données produites (non versionnées)
    ├── raw/                  brutes
    ├── processed/            propres, lues par le module 1
    └── rejected/             lignes écartées, avec leur motif
```

---

## 8. Démarrer

Prérequis : Linux (ou macOS / WSL), Python 3.12, Git. Docker à partir du module 1.

```bash
git clone https://github.com/abdoudjigo/senmarket.git
cd senmarket
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Puis suivre les guides dans l'ordre :

1. [Module 0 : générer et nettoyer les données](module_0/GUIDE.md)
2. [Module 1 : les bases de données](module_1/GUIDE.md)

---

*Fil rouge SenMarket · Parcours Data Engineering & Ops · Sonatel Académie, Orange Digital Center*

# Module 0 : générer et nettoyer les données

## Ce que raconte le module
1. SenMarket n'a aucune donnée propre : on les fabrique.
2. `generateur.py` crée d'abord une « vérité » cohérente (8 tables), puis l'abîme volontairement avec des défauts comptés.
3. `nettoyage.py` corrige ce qui est certain, étiquette ce qui reste utilisable, met le reste en quarantaine avec un motif.
4. Rien ne se perd en silence : pour chaque table, brut = accepté + rejeté.
5. `run_pipeline.py` enchaîne tout en une commande et renvoie 0 (succès) ou 1 (échec).

Les 8 tables et leurs colonnes : [docs/CONTRAT_DONNEES.md](../docs/CONTRAT_DONNEES.md).

## La carte : qui lit quoi, qui écrit où
    chemins.py ........ importé par tous : le seul fichier qui connaît les dossiers

    generateur.py ──écrit──> data/raw/date=X/        8 CSV bruts + bilan_generation.csv (défauts injectés)
                                     │
    nettoyage.py  ──lit──────────────┘
                  ──écrit──> data/processed/date=X/  8 CSV + 8 Parquet (lignes acceptées)  ──> lu par le module 1
                  ──écrit──> data/rejected/date=X/   *_rejetes.csv (avec raison_rejet), bilan_nettoyage.csv, motifs_rejet.csv

    run_pipeline.py ──appelle──> generateur (si --generer) ──> nettoyage ──> pytest
                    ──écrit──> logs/pipeline_X.log

Les fichiers ne se passent jamais de données en mémoire : ils se les passent par les dossiers de `data/`.
`X` = la date donnée par `--run-date`. Une date = un dossier = un jeu complet et indépendant.

## Les fichiers
| Fichier | Rôle | Lit | Écrit |
|---|---|---|---|
| chemins.py | calcule les chemins raw / processed / rejected | rien | rien |
| generateur.py | vérité propre, puis 7 défauts contrôlés | chemins.py | data/raw/date=X/ |
| nettoyage.py | corrige, étiquette ou rejette, avec cascade parent → enfant | data/raw/date=X/ | data/processed/ et data/rejected/ |
| run_pipeline.py | enchaîne génération, nettoyage, tests ; journalise | les deux ci-dessus | logs/ |
| tests/test_generateur.py | la vérité est cohérente et reproductible | rien | rien |
| tests/test_nettoyage.py | chaque règle, sur de petits jeux faits main | rien | rien (dossiers temporaires) |
| tests/test_qualite_donnees.py | qualité des vraies partitions (rejoué pour chaque partition) | data/processed, data/rejected | rien |

## Démarrer une séance
Tout se lance depuis la racine du dépôt (le chemin contient des espaces : toujours des guillemets).

    cd ~/"Documents/Orange Digital center/Parcours/senmarket"   # raccourci : smgo
    source .venv/bin/activate
    git status                                                  # propre, jamais de .env

## Tout relancer depuis zéro
    # générer + nettoyer + tester la partition de référence     (raccourci : sm0)
    python -m module_0.run_pipeline --run-date 2026-10-29 --generer --rows 10000 --defauts tous --ecraser

    # seulement re-nettoyer + tester le brut déjà présent         (raccourci : sm0n)
    python -m module_0.run_pipeline --run-date 2026-10-29

    # seulement les tests                                         (raccourci : smtest)
    python -m pytest -q module_0

Options de `run_pipeline` : `--generer`, `--ecraser`, `--rows N`, `--jours N`, `--defauts tous`, `--sans-tests`.
Partition « volume » pour le module 1 : `--run-date 2026-11-02 --generer --rows 200000 --defauts tous`.

## Voir que ça marche
Partition `2026-10-29`, 10 000 lignes demandées (10 500 brutes avec les 500 doublons injectés).

| Je veux voir... | Commande | Attendu |
|---|---|---|
| le pipeline réussir | `python -m module_0.run_pipeline --run-date 2026-10-29 ; echo $?` | étapes 1/3, 2/3, 3/3, code 0 |
| les défauts injectés (le corrigé) | `cat data/raw/date=2026-10-29/bilan_generation.csv` | 500 doublons, 80 dates futures, 100 outliers, 100 quantités négatives, 268 montants texte, 39 paiements orphelins, 800 montants manquants |
| rien ne se perd | `cat data/rejected/date=2026-10-29/bilan_nettoyage.csv` | lignes_commande 10500 = 9605 + 895 ; commandes 4000 = 3920 + 80 ; clients 3333/3333/0 |
| les défauts retrouvés | `cat data/rejected/date=2026-10-29/motifs_rejet.csv` | doublon_exact 500, date_future 80, aucun montant_incoherent |
| la cascade | même fichier | 80 commandes rejetées → 210 lignes et 117 paiements rejetés |
| pourquoi une ligne est rejetée | `head -3 data/rejected/date=2026-10-29/lignes_commande_rejetes.csv` | colonne raison_rejet |
| la reproductibilité | `sha256sum data/raw/date=2026-10-29/*.csv > /tmp/h1` puis régénérer, puis `sha256sum data/raw/date=2026-10-29/*.csv > /tmp/h2 && diff /tmp/h1 /tmp/h2 && echo identique` | identique |
| le refus d'écraser | `python -m module_0.run_pipeline --run-date 2026-10-29 --generer` | « existe déjà : relance avec --ecraser », code 1 |
| l'échec propre | `python -m module_0.run_pipeline --run-date 2030-01-01 ; ls data/raw` | message clair, code 1, aucun dossier créé |
| les tests | `python -m pytest -q module_0` | tout vert (8 tests de qualité par partition présente) |

Pourquoi 106 outliers et 103 quantités au lieu de 100 : les doublons sont injectés en dernier, une copie d'une ligne défectueuse porte aussi le défaut.
Pourquoi 117 paiements : 39 orphelins injectés + ~78 paiements des commandes rejetées (cascade).

## Quand ça casse
- « existe déjà : relance avec --ecraser » : voulu, la partition brute est protégée. Ajouter `--ecraser` si c'est voulu.
- `processed` pas à jour après `generateur --ecraser` : le générateur seul ne re-nettoie pas. Passer par `run_pipeline`.
- `DeprecationWarning` NumPy dans generateur.py : avertissement, pas une erreur. Non corrigé.
- Un `cd` qui échoue avec un chemin à espaces : mettre le chemin entre guillemets.

## Questions du jury
| Question | Réponse courte |
|---|---|
| Pourquoi générer propre puis abîmer ? | On connaît les défauts injectés, donc on vérifie que le nettoyage les retrouve (500 injectés, 500 retrouvés). |
| Relancé deux fois, c'est identique ? | Oui : la graine vient de 42 et de la date, jamais de l'heure. Preuve : sha256. |
| Pourquoi garder un client sans ville ? | Il reste utilisable : étiqueté « Inconnue » au lieu d'être supprimé. |
| Pourquoi recalculer un montant manquant ? | Quantité × prix le donne avec certitude ; rejeter perdrait 800 lignes de vente. |
| Copie exacte contre même clé différente ? | Copie : on garde la première. Contenus différents : rien ne permet de choisir, tout est rejeté. |
| 80 commandes rejetées, pourquoi 210 lignes ? | Cascade : ~2,5 lignes par commande, 80 × 2,5 ≈ 200. |
| Pourquoi Parquet ? | Il garde les types (entiers, dates) ; le CSV stocke tout en texte. Non mesuré. |
| Si ça plante au milieu ? | Rien n'est à moitié écrit : calcul en mémoire, écriture dans `.tmp`, puis renommage. |
| Pourquoi run_pipeline.py ? | Code de retour 0/1 fiable, lu plus tard par Airflow ; les raccourcis n'existent que dans mon `~/.bashrc`. |

Non fait, assumé : comparaison mesurée CSV/JSON/Parquet, défauts d'encodage, analyses et graphiques, méthode IQR (seuil fixe 1 000 000 XOF).

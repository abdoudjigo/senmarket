# Module 0 : notions à savoir défendre

## La chaîne en une phrase
Le générateur écrit des CSV bruts dans `data/raw/`, le nettoyage les lit et écrit les données propres
dans `data/processed/` et les rejets dans `data/rejected/`. Les fichiers de code ne se passent jamais de
données en mémoire : ils se les passent par des dossiers dans `data/`.

## Qui lit quoi, qui écrit quoi
| Fichier | Lit | Écrit |
|---|---|---|
| chemins.py | rien | rien (tous les autres l'importent pour connaître les dossiers) |
| generateur.py | chemins.py | data/raw/date=X/*.csv + bilan_generation.csv |
| nettoyage.py | chemins.py, data/raw/ | data/processed/ (CSV + Parquet), data/rejected/ |

## 1. Pourquoi générer propre, puis abîmer
- On génère d'abord une « vérité » cohérente, puis on injecte des défauts avec des taux contrôlés.
- On note le nombre exact de défauts dans `bilan_generation.csv`.
- Le nettoyage doit retrouver ces défauts : le bilan sert de corrigé pour vérifier qu'il est juste.
- Si on abîmait pendant la génération, on ne saurait plus ce qui est un défaut et ce qui est normal.
- En production on n'a jamais cette vérité : ici c'est ce qui rend le nettoyage testable.

## 2. Reproductibilité (sha256)
- La graine dépend d'un nombre fixe et de la date : mêmes paramètres, mêmes données.
- Le sha256 est une empreinte du contenu d'un fichier. Un seul caractère change, l'empreinte change.
- Deux exécutions avec la même empreinte prouvent que la génération est identique.
- Sans cela, aucune mesure ni aucun test ne sont comparables d'une exécution à l'autre.

## 3. La règle de décision du nettoyage
Question unique : peut-on retrouver la vraie valeur avec certitude ?
- Oui -> on corrige et on garde la ligne. Exemple : « 45 000 FCFA » devient 45000 ; un montant
  manquant est recalculé avec quantité x prix.
- Non, mais la ligne reste utilisable -> on étiquette. Exemple : ville manquante -> « Inconnue ».
- Non, et la garder fausserait les calculs -> quarantaine avec un motif. Exemple : prix de 99 999 999.
- Copie exacte -> on garde la première, les copies vont en quarantaine (`doublon_exact`).
- Même clé mais contenu différent -> on rejette toutes les occurrences (`cle_primaire_conflit`).
La règle qui ne bouge jamais : on ne perd jamais une ligne en silence (brut = accepté + rejeté).

## 4. La cascade
Une ligne fille n'est valide que si sa ligne parente a été acceptée.
- Une commande à date future est rejetée : on ne peut pas deviner la vraie date.
- Ses lignes et son paiement sont rejetés aussi (`cle_etrangere_invalide:commande_id`).
- Sinon, ils seraient orphelins dans les données propres, et PostgreSQL refuserait de les charger
  au Module 1.
- Pour cela, les tables sont nettoyées dans l'ordre des dépendances : parents d'abord.

## 5. Pourquoi Parquet à la sortie
Le Parquet garde les types (entiers, vraies dates) et il est rapide à lire. Un CSV stocke tout en
texte : un montant écrit « 45 000 FCFA » ne se calcule pas.

## 6. Pourquoi écrire dans un dossier temporaire puis renommer
Le nettoyage calcule tout en mémoire, écrit dans `.tmp`, puis renomme. Si le programme plante
au milieu, on ne voit jamais un dossier de sortie à moitié écrit.

## 7. Pourquoi chemins.py
Un seul endroit connaît les dossiers. Si on change l'organisation, on modifie un fichier.

## Les chiffres de ma partition 2026-10-29 (10 000 lignes de commande)
- 10 500 lignes brutes = 10 000 + 500 doublons injectés
- 80 commandes à date future rejetées, 210 lignes et 117 paiements rejetés par cascade
- 500 doublons exacts, 106 prix aberrants, 103 quantités invalides
- 800 montants manquants, 268 montants en texte, 266 clients sans ville : corrigés, pas rejetés

## 8. run_pipeline.py : une seule commande
- Enchaîne génération (si `--generer`), nettoyage, tests.
- Code de retour 0 si tout réussit, 1 sinon : c'est ce code qu'Airflow lira au Module 5.
- Refuse d'écraser des données brutes existantes sans `--ecraser`.
- Si la partition n'existe pas et qu'on ne demande pas de la générer : message clair, code 1, aucun dossier créé.
- Journalise chaque étape à l'écran et dans `logs/pipeline_AAAA-MM-JJ.log`.

## 9. Une partition = un dossier par date
`--run-date` décide du dossier `date=AAAA-MM-JJ`. Chaque partition est un jeu complet et indépendant.
On peut rejouer un jour sans toucher aux autres. Les identifiants se répètent d'une partition à l'autre
(CLI0000001 existe partout) : on ne les mélange jamais dans les mêmes tables.

## 10. Les tests (28 tests)
- `test_nettoyage.py` : un test par règle, sur de minuscules tableaux faits main, y compris deux tests d'erreur.
- `test_generateur.py` : la vérité est cohérente (clés uniques, zéro orphelin, montant = quantité x prix,
  pas de date future), reproductible, et un défaut inconnu est refusé.
- `test_qualite_donnees.py` : sur les vraies partitions, clés uniques, zéro clé étrangère orpheline,
  brut = accepté + rejeté, chaque rejet a un motif.
- `tmp_path` et `monkeypatch` permettent de tester sans toucher aux vraies données.
- Un test d'erreur vérifie un message clair, pas une trace de vingt lignes.

## Questions de soutenance (je dois savoir y répondre en 3 phrases)
1. Relance ton pipeline deux fois : montre que les empreintes sont identiques.
2. Pourquoi générer propre puis abîmer ?
3. Pourquoi cette ligne a-t-elle été rejetée ? Remonte jusqu'à sa cause.
4. Pourquoi 210 lignes de commande rejetées alors que 80 commandes l'ont été ?
5. Pourquoi garder un client sans ville (« Inconnue ») plutôt que le supprimer ?
6. Pourquoi recalculer un montant manquant plutôt que rejeter la ligne ?
7. Pourquoi Parquet à la sortie ?
8. Que se passe-t-il si je lance le pipeline sur une date sans données ?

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

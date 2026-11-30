# Contrat de données SenMarket

Montants en XOF, **entiers** (le franc CFA n'a pas de centimes). Données synthétiques.

## Trois décisions
- **Granularité** : une ligne de `commandes` = une commande ; une ligne de `lignes_commande` = un produit dans une commande. Le panier d'une commande = somme de ses lignes.
- **Identifiants** : texte stable avec préfixe (CLI0000001, VEN, PRD, CMD, LIG, PAI, AVI, NAV, SES). Un nom n'est jamais une clé.
- **Prix** : `produits.prix_catalogue_xof` = prix affiché ; `lignes_commande.prix_unitaire_xof` = prix réellement payé (±10 %). Le catalogue peut changer sans réécrire l'historique.

## Tables
| Table | Clé | Colonnes principales | Relations |
|---|---|---|---|
| clients | client_id | nom_client, email, telephone, ville, region, date_inscription | |
| vendeurs | vendeur_id | nom_vendeur, ville, region | |
| produits | produit_id | nom_produit, categorie, prix_catalogue_xof, actif | vendeur_id -> vendeurs |
| commandes | commande_id | date_commande, statut | client_id -> clients |
| lignes_commande | ligne_commande_id | quantite (>0), prix_unitaire_xof, montant_xof | commande_id, produit_id |
| paiements | paiement_id | methode_paiement, statut_paiement, montant_xof, date_paiement | commande_id -> commandes |
| avis | avis_id | note (1-5), date_avis | client_id, produit_id, commande_id |
| navigation | evenement_id | session_id, type_evenement, date_evenement | client_id (facultatif), produit_id |

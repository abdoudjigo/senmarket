-- Épreuves des contraintes : chaque tentative marquée "doit échouer" doit
-- produire une erreur PostgreSQL. Tout est annulé à la fin (ROLLBACK).
SET search_path TO :schema;
BEGIN;

-- Parents valides, nécessaires aux tests
INSERT INTO clients (client_id, nom_client, ville, region, date_inscription)
    VALUES ('CLI_T1', 'Client test', 'Dakar', 'Dakar', '2026-01-01');
INSERT INTO vendeurs (vendeur_id, nom_vendeur, ville, region)
    VALUES ('VEN_T1', 'Vendeur test', 'Dakar', 'Dakar');
INSERT INTO produits (produit_id, nom_produit, categorie, vendeur_id, prix_catalogue_xof, actif, stock)
    VALUES ('PRD_T1', 'Produit test', 'Test', 'VEN_T1', 1000, true, 5);
INSERT INTO commandes (commande_id, client_id, date_commande, statut)
    VALUES ('CMD_T1', 'CLI_T1', '2026-01-02', 'livree');

\echo '--- 1) FOREIGN KEY : paiement vers une commande inexistante (doit échouer)'
SAVEPOINT s;
INSERT INTO paiements (paiement_id, commande_id, methode_paiement, statut_paiement, montant_xof, date_paiement)
    VALUES ('PAI_T1', 'CMD_INEXISTANTE', 'wave', 'reussi', 1000, '2026-01-02');
ROLLBACK TO s;

\echo '--- 2) CHECK : stock négatif (doit échouer)'
SAVEPOINT s;
UPDATE produits SET stock = -1 WHERE produit_id = 'PRD_T1';
ROLLBACK TO s;

\echo '--- 2 bis) CHECK : quantité nulle (doit échouer)'
SAVEPOINT s;
INSERT INTO lignes_commande (ligne_commande_id, commande_id, produit_id, quantite, prix_unitaire_xof, montant_xof)
    VALUES ('LIG_T1', 'CMD_T1', 'PRD_T1', 0, 1000, 0);
ROLLBACK TO s;

\echo '--- 3) UNIQUE : même reference_transaction deux fois (le second doit échouer)'
INSERT INTO paiements (paiement_id, commande_id, methode_paiement, statut_paiement, montant_xof, date_paiement, reference_transaction)
    VALUES ('PAI_T2', 'CMD_T1', 'wave', 'reussi', 1000, '2026-01-02', 'WAV-TEST-1');
SAVEPOINT s;
INSERT INTO paiements (paiement_id, commande_id, methode_paiement, statut_paiement, montant_xof, date_paiement, reference_transaction)
    VALUES ('PAI_T3', 'CMD_T1', 'wave', 'reussi', 1000, '2026-01-02', 'WAV-TEST-1');
ROLLBACK TO s;

\echo '--- 4) NOT NULL : client sans nom (doit échouer)'
SAVEPOINT s;
INSERT INTO clients (client_id, nom_client, ville, region, date_inscription)
    VALUES ('CLI_T2', NULL, 'Dakar', 'Dakar', '2026-01-01');
ROLLBACK TO s;

\echo '--- 5) ON DELETE RESTRICT : supprimer un client qui a une commande (doit échouer)'
SAVEPOINT s;
DELETE FROM clients WHERE client_id = 'CLI_T1';
ROLLBACK TO s;

\echo '--- 6) UNIQUE et NULL : deux paiements sans référence (NULL) doivent PASSER'
INSERT INTO paiements (paiement_id, commande_id, methode_paiement, statut_paiement, montant_xof, date_paiement, reference_transaction)
    VALUES ('PAI_T4', 'CMD_T1', 'especes', 'reussi', 1000, '2026-01-02', NULL);
INSERT INTO paiements (paiement_id, commande_id, methode_paiement, statut_paiement, montant_xof, date_paiement, reference_transaction)
    VALUES ('PAI_T5', 'CMD_T1', 'especes', 'reussi', 1000, '2026-01-02', NULL);

\echo '--- 6 bis) UNIQUE et texte vide : le second texte vide doit échouer'
INSERT INTO paiements (paiement_id, commande_id, methode_paiement, statut_paiement, montant_xof, date_paiement, reference_transaction)
    VALUES ('PAI_T6', 'CMD_T1', 'especes', 'reussi', 1000, '2026-01-02', '');
SAVEPOINT s;
INSERT INTO paiements (paiement_id, commande_id, methode_paiement, statut_paiement, montant_xof, date_paiement, reference_transaction)
    VALUES ('PAI_T7', 'CMD_T1', 'especes', 'reussi', 1000, '2026-01-02', '');
ROLLBACK TO s;

ROLLBACK;  -- rien ne reste dans la base

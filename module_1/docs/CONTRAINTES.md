# Preuves des contraintes (messages réels de PostgreSQL)

SET
BEGIN
INSERT 0 1
INSERT 0 1
INSERT 0 1
INSERT 0 1
--- 1) FOREIGN KEY : paiement vers une commande inexistante (doit échouer)
SAVEPOINT
ERROR:  insert or update on table "paiements" violates foreign key constraint "paiements_commande_id_fkey"
DETAIL:  Key (commande_id)=(CMD_INEXISTANTE) is not present in table "commandes".
ROLLBACK
--- 2) CHECK : stock négatif (doit échouer)
SAVEPOINT
ERROR:  new row for relation "produits" violates check constraint "produits_stock_check"
DETAIL:  Failing row contains (PRD_T1, Produit test, Test, VEN_T1, 1000, t, -1, 2026-12-02 10:11:46.550455+00, 2026-12-02 10:11:46.550455+00).
ROLLBACK
--- 2 bis) CHECK : quantité nulle (doit échouer)
SAVEPOINT
ERROR:  new row for relation "lignes_commande" violates check constraint "lignes_commande_quantite_check"
DETAIL:  Failing row contains (LIG_T1, CMD_T1, PRD_T1, 0, 1000, 0, 2026-12-02 10:11:46.550455+00, 2026-12-02 10:11:46.550455+00).
ROLLBACK
--- 3) UNIQUE : même reference_transaction deux fois (le second doit échouer)
INSERT 0 1
SAVEPOINT
ERROR:  duplicate key value violates unique constraint "paiements_reference_transaction_key"
DETAIL:  Key (reference_transaction)=(WAV-TEST-1) already exists.
ROLLBACK
--- 4) NOT NULL : client sans nom (doit échouer)
SAVEPOINT
ERROR:  null value in column "nom_client" of relation "clients" violates not-null constraint
DETAIL:  Failing row contains (CLI_T2, null, null, null, Dakar, Dakar, 2026-01-01, 2026-12-02 10:11:46.550455+00, 2026-12-02 10:11:46.550455+00).
ROLLBACK
--- 5) ON DELETE RESTRICT : supprimer un client qui a une commande (doit échouer)
SAVEPOINT
ERROR:  update or delete on table "clients" violates foreign key constraint "commandes_client_id_fkey" on table "commandes"
DETAIL:  Key (client_id)=(CLI_T1) is still referenced from table "commandes".
ROLLBACK
--- 6) UNIQUE et NULL : deux paiements sans référence (NULL) doivent PASSER
INSERT 0 1
INSERT 0 1
--- 6 bis) UNIQUE et texte vide : le second texte vide doit échouer
INSERT 0 1
SAVEPOINT
ERROR:  duplicate key value violates unique constraint "paiements_reference_transaction_key"
DETAIL:  Key (reference_transaction)=() already exists.
ROLLBACK
ROLLBACK

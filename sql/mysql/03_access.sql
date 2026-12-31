-- Rights belong to roles, one table at a time. There is no grant on a whole database or on *.* anywhere:
-- MySQL adds rights up, so a wide SELECT would also open the vault, and no narrower grant could close it again.
DROP ROLE IF EXISTS r_teller, r_finance, r_analyst, r_privacy;
CREATE ROLE r_teller, r_finance, r_analyst, r_privacy;

GRANT SELECT ON bank_core.customer TO r_teller;
GRANT SELECT ON bank_core.account TO r_teller;
GRANT SELECT, INSERT ON bank_core.txn TO r_teller;
GRANT SELECT ON bank_vault.customer_pii TO r_teller;

GRANT SELECT ON bank_core.branch TO r_finance;
GRANT SELECT ON bank_core.account TO r_finance;
GRANT SELECT ON bank_core.txn TO r_finance;
GRANT SELECT ON bank_core.held TO r_finance;

GRANT SELECT ON bank_core.branch_month TO r_analyst;

GRANT SELECT, DELETE ON bank_vault.customer_pii TO r_privacy;

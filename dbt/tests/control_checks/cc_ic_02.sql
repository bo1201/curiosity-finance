-- IC-02  Subsidiary intercompany transactions booked outside the intercompany accounts
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ic']) }}

SELECT j.entity_id, j.je_id, j.je_date, j.reference, j.local_account, j.local_account_name, c.global_account,
       j.debit - j.credit AS local_amount, j.txn_amount AS usd_amount, j.memo
FROM {{ source('entities', 'journal_entries') }} j JOIN {{ source('entities', 'chart_of_accounts_local') }} c USING (entity_id, local_account)
WHERE j.reference LIKE 'IC-%' AND j.txn_currency = 'USD' AND c.statement = 'BS' AND j.je_date <= DATE '{{ close_date() }}'
  AND c.global_account NOT IN ('1000', '1900', '1910', '2900', '2910', '3000')

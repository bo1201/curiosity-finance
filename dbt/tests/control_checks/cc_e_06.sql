-- E-06  Share repurchases paid but recorded outside equity
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'e']) }}

SELECT j.je_id, j.je_date, j.account, j.party, j.debit - j.credit AS amount, j.memo
FROM {{ source('netsuite_reports', 'journal_entries') }} j
WHERE j.je_date <= DATE '{{ close_date() }}' AND LOWER(j.memo) LIKE '%repurchase%' AND j.account NOT IN ('1000', '3000') AND j.debit > 0

-- LN-03  Loan payments posted to an account other than cash, the loan or interest income
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ln']) }}

SELECT je_id, je_date, account, party, reference, debit - credit AS amount, memo
FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE reference LIKE 'LN-%' AND account NOT IN ('1000', '1600', '4100') AND je_date <= DATE '{{ close_date() }}'

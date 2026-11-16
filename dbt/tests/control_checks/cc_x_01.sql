-- X-01  Income tax payments booked to expense instead of the payable
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'x']) }}

SELECT je_id, je_date, account, debit, memo FROM {{ source('netsuite_reports', 'journal_entries') }}
WHERE memo LIKE 'Estimated tax payment%' AND account <> '2300' AND debit > 0

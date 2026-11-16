-- C-05  Deposits in transit / outstanding items at period-end that should clear in early November
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'c']) }}

SELECT b.posted_date, b.description, b.amount, b.reference FROM {{ source('raw_bank', 'bank_statement') }} b
WHERE b.posted_date > DATE '{{ close_date() }}'
  AND b.reference IN (SELECT reference FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account = '1000' AND je_date <= DATE '{{ close_date() }}')

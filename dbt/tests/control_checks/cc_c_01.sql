-- C-01  Bank transactions with no matching GL entry (by reference) through year-end
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'c']) }}

SELECT b.posted_date, b.description, b.amount, b.reference
FROM {{ source('raw_bank', 'bank_statement') }} b
LEFT JOIN (SELECT DISTINCT reference FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account = '1000') g ON g.reference = b.reference
WHERE b.posted_date BETWEEN DATE '2025-01-08' AND DATE '{{ close_date() }}' AND (g.reference IS NULL OR b.reference IS NULL)
ORDER BY b.posted_date

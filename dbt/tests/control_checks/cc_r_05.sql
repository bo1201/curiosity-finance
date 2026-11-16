-- R-05  Deferred revenue with a debit (negative) balance by customer in the GL
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'r']) }}

SELECT party AS customer, SUM(debit - credit) AS gl_balance
FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account = '2200' AND je_date <= DATE '{{ close_date() }}'
GROUP BY 1 HAVING SUM(debit - credit) > 1

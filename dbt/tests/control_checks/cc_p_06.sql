-- P-06  Prepaid amortization booked in the close month vs schedule, by expense account
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'p']) }}

WITH s AS (SELECT CAST(expense_account AS VARCHAR) AS account, SUM(scheduled_amortization) AS scheduled FROM {{ source('netsuite_reports', 'prepaid_schedule') }} WHERE period = '{{ close_period() }}' GROUP BY 1),
     g AS (SELECT account, SUM(debit - credit) AS booked FROM {{ source('netsuite_reports', 'journal_entries') }}
           WHERE period = '{{ close_period() }}' AND reference LIKE 'PPD-%' AND account <> '1400' GROUP BY 1)
SELECT COALESCE(s.account, g.account) AS expense_account, s.scheduled, g.booked, COALESCE(g.booked, 0) - COALESCE(s.scheduled, 0) AS difference
FROM s FULL OUTER JOIN g ON s.account = g.account
WHERE ABS(COALESCE(g.booked, 0) - COALESCE(s.scheduled, 0)) > 1

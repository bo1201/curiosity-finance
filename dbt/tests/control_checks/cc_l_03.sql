-- L-03  Lease liability split: GL current (2400) vs schedule current portion
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'l']) }}

WITH v AS (SELECT (SELECT -SUM(debit - credit) FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account = '2400' AND je_date <= DATE '{{ close_date() }}') AS gl_current,
                  (SELECT current_liability_end FROM {{ source('close_support', 'lease_schedule') }} WHERE month = '{{ close_period() }}') AS schedule_current)
SELECT gl_current, schedule_current, gl_current - schedule_current AS difference FROM v WHERE ABS(gl_current - schedule_current) > 1

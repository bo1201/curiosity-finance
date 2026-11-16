-- L-04  Straight-line lease cost in the close month: GL rent (6500) vs ASC 842 schedule
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'l']) }}

WITH v AS (SELECT (SELECT SUM(debit - credit) FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account = '6500' AND period = '{{ close_period() }}') AS gl_rent,
                  (SELECT straight_line_lease_cost FROM {{ source('close_support', 'lease_schedule') }} WHERE month = '{{ close_period() }}') AS schedule_cost)
SELECT gl_rent, schedule_cost, gl_rent - schedule_cost AS difference FROM v WHERE ABS(gl_rent - schedule_cost) > 1

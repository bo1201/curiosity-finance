-- I-03  Inventory GL vs perpetual records
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'i']) }}

WITH v AS (SELECT (SELECT SUM(debit - credit) FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account = '1300' AND je_date <= DATE '{{ close_date() }}') AS gl_balance,
                  (SELECT SUM(extended_cost) FROM {{ source('netsuite_reports', 'inventory_movements') }} WHERE date <= DATE '{{ close_date() }}') AS perpetual_value)
SELECT gl_balance, perpetual_value, gl_balance - perpetual_value AS difference FROM v WHERE ABS(gl_balance - perpetual_value) > 1

-- I-01  Inventory: perpetual subledger vs GL, and physical count vs perpetual
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'i']) }}

SELECT (SELECT ROUND(SUM(extended_cost), 2) FROM {{ source('netsuite_reports', 'inventory_movements') }} WHERE date <= DATE '{{ close_date() }}') AS perpetual_value,
       (SELECT ending_balance FROM {{ source('netsuite_reports', 'trial_balance_monthly') }} WHERE period = '{{ close_period() }}' AND account = '1300') AS gl_inventory

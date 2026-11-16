-- F-01  Capitalized items below the $2,500 threshold, or with negative cost (credits/rebates)
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'f']) }}

SELECT asset_id, description, vendor, in_service_date, cost FROM {{ source('netsuite_reports', 'fixed_asset_register') }}
WHERE cost < 2500 ORDER BY cost

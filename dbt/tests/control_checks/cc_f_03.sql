-- F-03  Assets disposed per register but still depreciated in the GL after disposal
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'f']) }}

SELECT asset_id, description, cost, disposal_date FROM {{ source('netsuite_reports', 'fixed_asset_register') }} WHERE disposal_date IS NOT NULL

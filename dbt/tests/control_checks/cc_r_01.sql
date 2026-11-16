-- R-01  Hardware revenue recognized in FY2026 YTD for orders that ship after year-end (cutoff)
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'r']) }}

SELECT s.contract_id, s.customer_name, s.sku, s.quantity, s.ship_date
FROM {{ source('netsuite_reports', 'hardware_shipments') }} s WHERE s.ship_date > DATE '{{ close_date() }}'

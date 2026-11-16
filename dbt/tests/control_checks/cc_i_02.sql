-- I-02  Physical count vs perpetual quantity by SKU
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'i']) }}

SELECT sku, description, perpetual_qty, physical_count_qty, perpetual_qty - physical_count_qty AS variance_qty,
       (perpetual_qty - physical_count_qty) * unit_cost AS variance_value
FROM {{ source('close_support', 'inventory_count_2026_10_31') }} WHERE perpetual_qty <> physical_count_qty

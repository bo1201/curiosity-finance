-- I-01 part 2  (continued)
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'i']) }}

SELECT sku, perpetual_qty, physical_count_qty, perpetual_qty - physical_count_qty AS shrink_units,
       (perpetual_qty - physical_count_qty) * unit_cost AS shrink_value
FROM {{ source('close_support', 'inventory_count_2026_10_31') }} WHERE perpetual_qty <> physical_count_qty

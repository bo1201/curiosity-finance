-- F-05  Depreciation expense in the close month: GL 6600 vs register (active, in-life assets)
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'f']) }}

WITH v AS (SELECT (SELECT SUM(debit - credit) FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account = '6600' AND period = '{{ close_period() }}') AS gl_depreciation,
                  (SELECT SUM(monthly_depreciation) FROM {{ source('netsuite_reports', 'fixed_asset_register') }}
                   WHERE in_service_date <= DATE '{{ close_date() }}' AND (disposal_date IS NULL OR disposal_date > DATE '{{ close_date() }}')
                     AND DATEDIFF('month', DATE_TRUNC('month', in_service_date), DATE '{{ close_period() }}-01') < useful_life_months) AS register_depreciation)
SELECT gl_depreciation, register_depreciation, gl_depreciation - register_depreciation AS difference FROM v WHERE ABS(gl_depreciation - register_depreciation) > 1

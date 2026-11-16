-- F-06  Accumulated depreciation: GL 1750 vs register
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'f']) }}

WITH v AS (SELECT (SELECT -SUM(debit - credit) FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account = '1750' AND je_date <= DATE '{{ close_date() }}') AS gl_accumulated,
                  (SELECT SUM(monthly_depreciation * LEAST(useful_life_months, DATEDIFF('month', DATE_TRUNC('month', in_service_date), DATE '{{ close_period() }}-01') + 1))
                   FROM {{ source('netsuite_reports', 'fixed_asset_register') }}
                   WHERE in_service_date <= DATE '{{ close_date() }}' AND (disposal_date IS NULL OR disposal_date > DATE '{{ close_date() }}')) AS register_accumulated)
SELECT gl_accumulated, register_accumulated, gl_accumulated - register_accumulated AS difference FROM v WHERE ABS(gl_accumulated - register_accumulated) > 1

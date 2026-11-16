-- AC-05  Compute accrual by vendor at period-end vs current-month usage dashboards (and stale prior-month accruals)
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ac']) }}

WITH gl AS (SELECT party AS vendor, SUM(credit - debit) AS gl_accrual FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account = '2130' GROUP BY 1),
u AS (SELECT vendor, usage_cost FROM {{ source('raw_vendor_portals', 'compute_usage') }} WHERE usage_month = '{{ close_period() }}' AND vendor <> 'Google Cloud'
      UNION ALL SELECT 'Google Cloud', overage_billed FROM {{ source('raw_vendor_portals', 'gcp_commitment_statement') }} WHERE usage_month = '{{ close_period() }}')
SELECT COALESCE(gl.vendor, u.vendor) AS vendor, ROUND(gl.gl_accrual, 2) AS gl_accrual, u.usage_cost AS period_usage,
       ROUND(COALESCE(gl.gl_accrual, 0) - COALESCE(u.usage_cost, 0), 2) AS difference
FROM gl FULL OUTER JOIN u ON u.vendor = gl.vendor
WHERE ABS(COALESCE(gl.gl_accrual, 0) - COALESCE(u.usage_cost, 0)) > 0.05 * COALESCE(u.usage_cost, 1000)

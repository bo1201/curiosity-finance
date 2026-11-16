-- TX-03  Deferred tax provision entries missing from the GL (by quarter, 2025+)
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'tx']) }}

SELECT tax_year, quarter, deferred_tax_expense
FROM {{ source('close_support', 'tax_provision_workpaper') }} w
WHERE w.quarter_end BETWEEN DATE '{{ prior_fy_start() }}' AND DATE '{{ close_date() }}'
  AND NOT EXISTS (SELECT 1 FROM {{ source('netsuite_reports', 'journal_entries') }} j WHERE j.account = '2600' AND j.reference = 'DTX-' || CAST(w.tax_year AS VARCHAR) || w.quarter)

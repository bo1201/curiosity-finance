-- TX-04  Book depreciation in the tax workpaper vs GL depreciation, by quarter (2025+)
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'tx']) }}

WITH g AS (SELECT CAST(YEAR(je_date) AS VARCHAR) || '-Q' || CAST(QUARTER(je_date) AS VARCHAR) AS qtr, SUM(debit - credit) AS gl_dep
           FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account = '6600' AND je_date BETWEEN DATE '{{ prior_fy_start() }}' AND DATE '{{ date_plus_months(-1) }}' GROUP BY 1)
SELECT w.tax_year, w.quarter, w.book_depreciation, g.gl_dep, w.book_depreciation - COALESCE(g.gl_dep, 0) AS difference
FROM {{ source('close_support', 'tax_provision_workpaper') }} w LEFT JOIN g ON g.qtr = CAST(w.tax_year AS VARCHAR) || '-' || w.quarter
WHERE w.quarter_end BETWEEN DATE '{{ prior_fy_start() }}' AND DATE '{{ date_plus_months(-1) }}' AND ABS(w.book_depreciation - COALESCE(g.gl_dep, 0)) > 1

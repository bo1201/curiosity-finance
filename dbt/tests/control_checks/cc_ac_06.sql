-- AC-06  Accruals with a GL balance and no support for the close month (stale / unsupported)
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ac']) }}

WITH g AS (SELECT account, COALESCE(party, '(no party)') AS party, SUM(debit - credit) AS gl
           FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account IN ('2100', '2120', '2130') AND je_date <= DATE '{{ close_date() }}' GROUP BY 1, 2),
     sup AS (SELECT '2100' AS account, firm AS party FROM {{ source('raw_vendor_portals', 'legal_fee_estimates') }} WHERE service_month = '{{ close_period() }}'
             UNION SELECT '2120', consultant_firm FROM {{ source('raw_vendor_portals', 'consulting_timesheets') }} WHERE service_month = '{{ close_period() }}'
             UNION SELECT '2130', vendor FROM {{ source('raw_vendor_portals', 'compute_usage') }} WHERE usage_month = '{{ close_period() }}')
SELECT g.account, g.party, g.gl FROM g WHERE ABS(g.gl) > 1 AND NOT EXISTS (SELECT 1 FROM sup WHERE sup.account = g.account AND sup.party = g.party)

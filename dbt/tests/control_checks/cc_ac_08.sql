-- AC-08  Prior-month accruals not reversed on day 1 of the close month
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ac']) }}

SELECT j.account, j.party, j.reference, SUM(j.debit - j.credit) AS amount
FROM {{ source('netsuite_reports', 'journal_entries') }} j
WHERE j.account IN ('2100', '2110', '2120', '2130') AND j.reference LIKE 'ACC-%-{{ period_minus(1) }}'
  AND NOT EXISTS (SELECT 1 FROM {{ source('netsuite_reports', 'journal_entries') }} r WHERE r.account = j.account AND r.reference = j.reference || '-REV' AND r.period = '{{ close_period() }}')
GROUP BY 1, 2, 3

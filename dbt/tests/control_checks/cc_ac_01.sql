-- AC-01  Accrued balances by party that have not moved for 3+ months (stale accruals)
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ac']) }}

WITH m AS (SELECT account, party, period, SUM(credit - debit) AS activity FROM {{ source('netsuite_reports', 'journal_entries') }}
           WHERE account IN ('2100', '2120', '2130') AND period BETWEEN '{{ fy_start_period() }}' AND '{{ close_period() }}' GROUP BY 1, 2, 3),
bal AS (SELECT account, party, SUM(credit - debit) AS balance FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account IN ('2100', '2120', '2130') GROUP BY 1, 2)
SELECT bal.account, bal.party, ROUND(bal.balance, 2) AS balance,
       MAX(CASE WHEN ABS(m.activity) > 0.005 THEN m.period END) AS last_activity
FROM bal LEFT JOIN m ON m.account = bal.account AND m.party = bal.party
WHERE ABS(bal.balance) > 0.005
GROUP BY bal.account, bal.party, bal.balance
HAVING MAX(CASE WHEN ABS(m.activity) > 0.005 THEN m.period END) <= '{{ period_minus(3) }}' OR bal.party IS NULL OR bal.party = ''

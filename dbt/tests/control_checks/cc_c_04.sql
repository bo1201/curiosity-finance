-- C-04  Customer deposits liability by customer: debit (negative) balances = deposit applied more than once
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'c']) }}

SELECT party AS customer, ROUND(SUM(credit - debit), 2) AS deposit_liability
FROM {{ source('netsuite_reports', 'journal_entries') }}
WHERE account = '2250'
GROUP BY party
HAVING SUM(credit - debit) < -0.005

-- IC-03  Subsidiary USD intercompany balances not remeasured at the month-end closing rate
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ic']) }}

WITH b AS (SELECT j.entity_id, j.local_account, MAX(c.local_account_name) AS account_name,
                  SUM(j.debit - j.credit) AS local_balance, SUM(CASE WHEN j.txn_currency = 'USD' THEN CAST(j.txn_amount AS DOUBLE) ELSE 0 END) AS usd_balance
           FROM {{ source('entities', 'journal_entries') }} j JOIN {{ source('entities', 'chart_of_accounts_local') }} c USING (entity_id, local_account)
           WHERE c.global_account IN ('1900', '2900', '2910') AND j.je_date <= DATE '{{ close_date() }}' GROUP BY 1, 2)
SELECT b.entity_id, b.local_account, b.account_name, b.local_balance, b.usd_balance, f.closing_rate,
       ROUND(b.usd_balance / f.closing_rate, 2) AS local_at_closing_rate,
       ROUND(b.usd_balance / f.closing_rate - b.local_balance, 2) AS remeasurement_needed
FROM b JOIN {{ source('entities', 'entities') }} e USING (entity_id) JOIN {{ source('entities', 'fx_rates') }} f ON f.currency = e.functional_currency AND f.period = '{{ close_period() }}'
WHERE ABS(b.usd_balance / f.closing_rate - b.local_balance) > 1

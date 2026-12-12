-- IC-03  Subsidiary USD intercompany balances not remeasured at the month-end closing rate (schedule USD vs TB local)
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ic']) }}

WITH b AS (SELECT entity_id, local_account, MAX(local_account_name) AS account_name, SUM(usd_amount) AS usd_balance
           FROM {{ source('entities', 'ic_schedule') }} WHERE period <= '{{ close_period() }}' AND global_account IN ('1900', '2900', '2910') GROUP BY 1, 2),
     t AS (SELECT entity_id, local_account, ending_balance AS local_balance FROM {{ source('entities', 'trial_balance_monthly') }} WHERE period = '{{ close_period() }}')
SELECT b.entity_id, b.local_account, b.account_name, t.local_balance, b.usd_balance, f.closing_rate,
       ROUND(b.usd_balance / f.closing_rate, 2) AS local_at_closing_rate,
       ROUND(b.usd_balance / f.closing_rate - t.local_balance, 2) AS remeasurement_needed
FROM b JOIN t USING (entity_id, local_account) JOIN {{ source('entities', 'entities') }} e USING (entity_id)
JOIN {{ source('entities', 'fx_rates') }} f ON f.currency = e.functional_currency AND f.period = '{{ close_period() }}'
WHERE ABS(b.usd_balance / f.closing_rate - t.local_balance) > 1

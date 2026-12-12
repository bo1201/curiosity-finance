-- IC-06  Subsidiary intercompany schedule agrees to its trial balance intercompany accounts (local currency)
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ic']) }}

WITH s AS (SELECT entity_id, local_account, SUM(local_amount) AS schedule_local FROM {{ source('entities', 'ic_schedule') }}
           WHERE period <= '{{ close_period() }}' AND global_account IN ('1900', '1910', '2900', '2910', '3000') GROUP BY 1, 2),
     t AS (SELECT x.entity_id, x.local_account, x.local_account_name, x.ending_balance AS tb_local
           FROM {{ source('entities', 'trial_balance_monthly') }} x JOIN {{ source('entities', 'chart_of_accounts_local') }} c USING (entity_id, local_account)
           WHERE x.period = '{{ close_period() }}' AND c.global_account IN ('1900', '1910', '2900', '2910', '3000'))
SELECT t.entity_id, t.local_account, t.local_account_name, t.tb_local, COALESCE(s.schedule_local, 0) AS schedule_local,
       ROUND(t.tb_local - COALESCE(s.schedule_local, 0), 2) AS difference
FROM t LEFT JOIN s USING (entity_id, local_account)
WHERE ABS(t.tb_local - COALESCE(s.schedule_local, 0)) > 0.05

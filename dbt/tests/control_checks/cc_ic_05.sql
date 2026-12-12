-- IC-05  Subsidiary deliverables for the close month received: trial balance (in balance) and intercompany schedule
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ic']) }}

WITH e AS (SELECT entity_id, entity_name FROM {{ source('entities', 'entities') }} WHERE parent_entity_id IS NOT NULL AND parent_entity_id <> ''),
     t AS (SELECT entity_id, COUNT(*) AS accounts, ROUND(SUM(ending_balance), 2) AS out_of_balance
           FROM {{ source('entities', 'trial_balance_monthly') }} WHERE period = '{{ close_period() }}' GROUP BY 1),
     s AS (SELECT entity_id, COUNT(*) AS schedule_lines FROM {{ source('entities', 'ic_schedule') }} WHERE period = '{{ close_period() }}' GROUP BY 1)
SELECT e.entity_id, e.entity_name, t.accounts, t.out_of_balance, s.schedule_lines,
       CASE WHEN t.entity_id IS NULL THEN 'Trial balance not received'
            WHEN s.entity_id IS NULL THEN 'Intercompany schedule not received'
            ELSE 'Trial balance out of balance' END AS issue
FROM e LEFT JOIN t USING (entity_id) LEFT JOIN s USING (entity_id)
WHERE t.entity_id IS NULL OR s.entity_id IS NULL OR ABS(t.out_of_balance) > 0.05

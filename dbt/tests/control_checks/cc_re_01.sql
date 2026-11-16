-- RE-01  Retained earnings roll-forward: opening RE + prior-year net income vs trial balance
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 're']) }}

WITH v AS (SELECT (SELECT SUM(debit - credit) FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account = '3100' AND je_id = 'JE-OB-20241231')
                    + (SELECT SUM(ending_balance) FROM {{ source('netsuite_reports', 'trial_balance_monthly') }} WHERE statement = 'PL' AND period = '{{ prior_fy_end_period() }}') AS roll_forward,
                  (SELECT ending_balance FROM {{ source('netsuite_reports', 'trial_balance_monthly') }} WHERE account = '3100' AND period = '{{ close_period() }}') AS trial_balance)
SELECT roll_forward, trial_balance, roll_forward - trial_balance AS difference FROM v WHERE ABS(roll_forward - trial_balance) > 1

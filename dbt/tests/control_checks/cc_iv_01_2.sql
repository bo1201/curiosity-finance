-- IV-01 part 2  (continued)
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'iv']) }}

SELECT (SELECT ROUND(SUM(amortized_cost), 2) FROM {{ source('raw_bank', 'investment_statements') }} WHERE statement_date = DATE '{{ close_date() }}'
          AND holding_id LIKE 'TB%') AS broker_tbills,
       (SELECT ending_balance FROM {{ source('netsuite_reports', 'trial_balance_monthly') }} WHERE period = '{{ close_period() }}' AND account = '1500') AS gl_1500

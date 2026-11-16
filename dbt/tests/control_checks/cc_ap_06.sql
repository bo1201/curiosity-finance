-- AP-06  Ramp funds that should be POs: limit above $50K, or several vendors under one fund
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ap']) }}

SELECT fund_id, fund_name, owner, spend_limit, spend_to_date, distinct_merchants FROM {{ source('raw_ramp', 'ramp_funds') }}
WHERE spend_limit > 50000 OR (distinct_merchants >= 4 AND spend_to_date > 25000 AND fund_id NOT LIKE 'FUND-___-%')

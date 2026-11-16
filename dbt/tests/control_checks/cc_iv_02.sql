-- IV-02  Investments with fair value below carrying amount (impairment assessment)
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'iv']) }}

SELECT holding_id, description, amortized_cost, fair_value, fair_value - amortized_cost AS shortfall
FROM {{ source('raw_bank', 'investment_statements') }} WHERE statement_date = DATE '{{ close_date() }}' AND fair_value < amortized_cost - 0.005

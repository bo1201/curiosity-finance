-- IV-01  Investments: maturity within 12 months still classified long-term, fair value below cost (impairment indicator),
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'iv']) }}

SELECT holding_id, description, maturity_date, original_cost, fair_value,
       CASE WHEN maturity_date <= DATE '{{ date_plus_months(12) }}' AND holding_id NOT LIKE 'TB%' THEN 'Reclass to short-term'
            WHEN fair_value < original_cost * 0.8 THEN 'Impairment indicator' END AS issue
FROM {{ source('raw_bank', 'investment_statements') }}
WHERE statement_date = DATE '{{ close_date() }}'
  AND ((maturity_date <= DATE '{{ date_plus_months(12) }}' AND holding_id NOT LIKE 'TB%') OR fair_value < original_cost * 0.8)

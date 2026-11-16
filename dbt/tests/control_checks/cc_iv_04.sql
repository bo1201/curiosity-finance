-- IV-04  Investments: GL (1500 + 1800) vs custodian amortized cost
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'iv']) }}

WITH v AS (SELECT (SELECT SUM(debit - credit) FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account IN ('1500', '1800') AND je_date <= DATE '{{ close_date() }}') AS gl_balance,
                  (SELECT SUM(amortized_cost) FROM {{ source('raw_bank', 'investment_statements') }} WHERE statement_date = DATE '{{ close_date() }}') AS custodian_amortized_cost)
SELECT gl_balance, custodian_amortized_cost, gl_balance - custodian_amortized_cost AS difference FROM v WHERE ABS(gl_balance - custodian_amortized_cost) > 1

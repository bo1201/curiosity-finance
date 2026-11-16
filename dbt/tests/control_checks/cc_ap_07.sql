-- AP-07  Ramp card payable: GL vs Ramp statement balance
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ap']) }}

SELECT (SELECT ROUND(SUM(credit - debit), 2) FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account = '2010') AS gl_ramp_payable,
       (SELECT statement_balance FROM {{ source('raw_ramp', 'ramp_statements') }} WHERE statement_month = '{{ close_period() }}') AS ramp_statement_unpaid

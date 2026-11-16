-- LN-01  Loan receivable: GL vs principal per amortization schedule
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ln']) }}

WITH v AS (SELECT (SELECT SUM(debit - credit) FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account = '1600' AND je_date <= DATE '{{ close_date() }}') AS gl_balance,
                  (SELECT ending_principal FROM {{ source('close_support', 'loan_amortization_schedule') }} WHERE due_date <= DATE '{{ close_date() }}' ORDER BY payment_no DESC LIMIT 1) AS schedule_principal)
SELECT gl_balance, schedule_principal, gl_balance - schedule_principal AS difference FROM v WHERE ABS(gl_balance - schedule_principal) > 1

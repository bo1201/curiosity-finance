-- LN-02  Scheduled loan payments (2025+) with no principal reduction posted to the loan
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ln']) }}

SELECT s.loan_id, s.payment_no, s.due_date, s.payment, s.principal
FROM {{ source('close_support', 'loan_amortization_schedule') }} s
WHERE s.due_date BETWEEN DATE '{{ prior_fy_start() }}' AND DATE '{{ close_date() }}'
  AND NOT EXISTS (SELECT 1 FROM {{ source('netsuite_reports', 'journal_entries') }} j WHERE j.account = '1600'
                  AND j.reference = s.loan_id || '-P' || LPAD(CAST(s.payment_no AS VARCHAR), 2, '0'))

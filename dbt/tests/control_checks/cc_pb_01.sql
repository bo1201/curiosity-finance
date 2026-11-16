-- PB-01  Benefit census lines for employees terminated before the coverage month
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'pb']) }}

SELECT c.provider, c.coverage_month, c.employee_name, e.termination_date, c.premium
FROM {{ source('raw_payroll', 'benefit_census') }} c JOIN {{ source('raw_payroll', 'employees') }} e ON e.employee_id = c.employee_id
WHERE e.termination_date IS NOT NULL
  AND DATEDIFF('day', e.termination_date, CAST(c.coverage_month || '-01' AS DATE)) > 31   -- beyond the final-paycheck month

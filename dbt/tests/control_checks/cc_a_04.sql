-- A-04  Research grants / customer credits: which GL account they hit (should be 4090 contra revenue)
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'a']) }}

SELECT g.grant_id, g.customer_name, g.amount, g.gl_account_booked, g.required_accounting
FROM {{ source('netsuite_reports', 'research_grants') }} g
WHERE g.gl_account_booked <> '4090'

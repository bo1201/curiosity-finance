-- C-03  Customer deposit account: deposits unapplied more than 60 days
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'c']) }}

SELECT deposit_id, customer_name, received_date, amount, status,
       DATEDIFF('day', received_date, DATE '{{ close_date() }}') AS days_unapplied
FROM {{ source('netsuite_reports', 'customer_deposits') }}
WHERE status = 'Unapplied' AND DATEDIFF('day', received_date, DATE '{{ close_date() }}') > 60

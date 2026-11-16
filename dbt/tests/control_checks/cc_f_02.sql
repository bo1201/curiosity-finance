-- F-02  Ramp refunds / credits on capitalized purchases that never synced to the GL
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'f']) }}

SELECT txn_date, merchant, amount, gl_account, sync_status FROM {{ source('raw_ramp', 'ramp_transactions') }}
WHERE sync_status <> 'Synced'

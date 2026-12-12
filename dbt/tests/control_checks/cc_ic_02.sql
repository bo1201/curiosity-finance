-- IC-02  Intercompany entries on the subsidiary schedule coded outside the intercompany accounts
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ic']) }}

SELECT entity_id, period, reference, local_account, local_account_name, global_account, usd_amount, local_amount, description
FROM {{ source('entities', 'ic_schedule') }}
WHERE period <= '{{ close_period() }}' AND line_type <> 'Asset purchase' AND global_account NOT IN ('1900', '1910', '2900', '2910', '3000', '4500', '5900', '7110')

-- AP-09  Vendor coding consistency: bills from cost-of-revenue vendors coded outside cost of revenue / balance sheet
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ap']) }}

SELECT bill_id, vendor, bill_date, amount, gl_account, description FROM {{ source('netsuite_reports', 'ap_bills') }}
WHERE vendor IN ('Anthropic', 'OpenAI', 'Google Cloud', 'Amazon Web Services', 'Baseten', 'CoreWeave')
  AND gl_account NOT LIKE '5%' AND gl_account NOT IN ('1450', '1400')

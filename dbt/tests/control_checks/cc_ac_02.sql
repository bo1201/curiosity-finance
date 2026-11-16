-- AC-02  Manual JEs: weekend, no approver, creator = approver, or round amounts >= $25K
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ac']) }}

SELECT DISTINCT je_id, je_date, created_by, approved_by, created_at, memo
FROM {{ source('netsuite_reports', 'journal_entries') }}
WHERE source = 'Manual' AND je_date >= DATE '{{ fy_start() }}' AND (approved_by IS NULL OR approved_by = created_by OR DAYOFWEEK(CAST(created_at AS DATE)) IN (0, 6)
                             OR (debit >= 25000 AND MOD(CAST(debit AS INTEGER), 1000) = 0 AND debit = CAST(debit AS INTEGER)))

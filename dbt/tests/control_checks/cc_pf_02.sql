-- PF-02  Rate used vs contract rate schedule (phase-out steps by quarter)
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'pf']) }}

SELECT p.partner_id, p.quarter, p.fee_rate AS rate_used, r.contract_rate, COUNT(*) AS lines,
       ROUND(SUM(p.fee_base * (p.fee_rate - COALESCE(r.contract_rate, 0))), 2) AS fee_difference
FROM {{ source('raw_partners', 'partner_fee_calculation') }} p
LEFT JOIN {{ source('raw_partners', 'partner_rate_schedule') }} r ON r.partner_id = p.partner_id AND r.quarter = p.quarter
WHERE p.partner_id <> 'PTR-05' AND ABS(p.fee_rate - COALESCE(r.contract_rate, -1)) > 0.00001
GROUP BY 1, 2, 3, 4 ORDER BY 1, 2

-- E-03  Option exercise proceeds: Carta vs GL APIC (2025+)
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'e']) }}

WITH g AS (SELECT je_date, party, -SUM(debit - credit) AS gl_apic FROM {{ source('netsuite_reports', 'journal_entries') }}
           WHERE account = '3000' AND reference LIKE 'EX-%' GROUP BY 1, 2)
SELECT e.grant_id, e.employee_name, e.exercise_date, e.cash_received, g.gl_apic
FROM {{ source('raw_carta', 'equity_exercises') }} e LEFT JOIN g ON g.je_date = e.exercise_date AND g.party = e.employee_name
WHERE e.exercise_date BETWEEN DATE '{{ prior_fy_start() }}' AND DATE '{{ close_date() }}' AND ABS(COALESCE(g.gl_apic, 0) - e.cash_received) > 0.005

-- 08  People and equity: employee payroll -> department -> GL, and Carta stock comp -> GL

-- a) Headcount and fully loaded payroll cost by department, FY2026 YTD (employee register)
SELECT e.department_category, p.department, COUNT(DISTINCT p.employee_id) AS employees_paid,
       ROUND(SUM(p.gross_wages), 0) AS gross_wages, ROUND(SUM(p.employer_taxes), 0) AS employer_taxes,
       ROUND(SUM(p.benefits), 0) AS benefits, ROUND(SUM(p.total_cost), 0) AS total_cost
FROM raw_payroll.payroll_register_by_employee p JOIN raw_payroll.employees e ON e.employee_id = p.employee_id
WHERE p.pay_date BETWEEN DATE '2026-01-01' AND DATE '2026-10-31'
GROUP BY e.department_category, p.department
ORDER BY 1, 2;

-- b) Payroll: employee register vs GL payroll entries by department (6000/6010/6020 opex + 5060 COGS)
WITH reg AS (
    SELECT department_id, SUM(total_cost) AS register_cost
    FROM raw_payroll.payroll_register_by_employee
    WHERE pay_date BETWEEN DATE '2026-01-01' AND DATE '2026-10-31'
    GROUP BY 1
),
gl AS (
    SELECT department_id, SUM(debit - credit) AS gl_cost
    FROM netsuite_reports.journal_entries
    WHERE source = 'Payroll' AND account IN ('6000', '6010', '6020', '5060') AND period BETWEEN '2026-01' AND '2026-10'
    GROUP BY 1
)
SELECT r.department_id, ROUND(r.register_cost, 2) AS register_cost, ROUND(g.gl_cost, 2) AS gl_cost,
       ROUND(g.gl_cost - r.register_cost, 2) AS difference
FROM reg r LEFT JOIN gl g ON g.department_id = r.department_id
ORDER BY 1;

-- c) Stock-based compensation by department: Carta ASC 718 report vs GL 6070
WITH carta AS (
    SELECT department_id, SUM(expense) AS carta_sbc FROM raw_carta.equity_sbc_expense WHERE month BETWEEN '2026-01' AND '2026-10' GROUP BY 1
),
gl AS (
    SELECT department_id, SUM(debit - credit) AS gl_sbc FROM netsuite_reports.journal_entries
    WHERE account = '6070' AND period BETWEEN '2026-01' AND '2026-10' GROUP BY 1
)
SELECT COALESCE(c.department_id, g.department_id) AS department_id, ROUND(c.carta_sbc, 2) AS carta_sbc,
       ROUND(g.gl_sbc, 2) AS gl_sbc, ROUND(COALESCE(g.gl_sbc, 0) - COALESCE(c.carta_sbc, 0), 2) AS difference
FROM carta c FULL OUTER JOIN gl g ON g.department_id = c.department_id
ORDER BY 1;

-- d) Option pool summary at 10/31/2026 (Carta)
SELECT COUNT(*) AS grants, SUM(shares_granted) AS shares_granted, SUM(exercised_shares) AS exercised,
       SUM(cancelled_shares) AS cancelled, SUM(outstanding_options_at_period_end) AS outstanding,
       SUM(CASE WHEN status = 'Outstanding' THEN vested_shares_at_period_end ELSE 0 END) AS vested_outstanding,
       SUM(unvested_shares_at_period_end) AS unvested
FROM raw_carta.equity_option_grants;

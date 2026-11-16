-- 04  P&L by department category (R&D / S&M / G&A) and department, FY2026 YTD
-- Cost of revenue (5xxx) and opex (6xxx) both carry departments, so split by account type AND department.

-- a) Cost of revenue vs opex by department category, FY2026 YTD
SELECT department_category,
       ROUND(SUM(CASE WHEN account LIKE '5%' THEN debit - credit ELSE 0 END), 0) AS cost_of_revenue,
       ROUND(SUM(CASE WHEN account LIKE '6%' THEN debit - credit ELSE 0 END), 0) AS operating_expense,
       ROUND(SUM(debit - credit), 0) AS total
FROM netsuite_reports.journal_entries
WHERE period BETWEEN '2026-01' AND '2026-10'
  AND department_category IS NOT NULL
GROUP BY department_category
ORDER BY department_category;

-- b) FY2026 YTD by department and account
SELECT department_category, department, account, account_name, ROUND(SUM(debit - credit), 0) AS fy2026_ytd
FROM netsuite_reports.journal_entries
WHERE period BETWEEN '2026-01' AND '2026-10'
  AND department_category IS NOT NULL
GROUP BY department_category, department, account, account_name
ORDER BY department_category, department, account;

-- c) Payroll cost and headcount by department (register vs GL)
WITH reg AS (
    SELECT department, SUM(total_cost) AS register_cost, MAX(headcount) AS max_headcount
    FROM raw_payroll.payroll_register
    WHERE pay_date BETWEEN DATE '2026-01-01' AND DATE '2026-10-31'
    GROUP BY department
),
gl AS (
    SELECT department, SUM(debit - credit) AS gl_cost
    FROM netsuite_reports.journal_entries
    WHERE account IN ('6000', '5060') AND period BETWEEN '2026-01' AND '2026-10' AND source = 'Payroll'
    GROUP BY department
)
SELECT reg.department, reg.max_headcount, ROUND(reg.register_cost, 2) AS register_cost, ROUND(gl.gl_cost, 2) AS gl_cost,
       ROUND(gl.gl_cost - reg.register_cost, 2) AS difference
FROM reg LEFT JOIN gl ON gl.department = reg.department
ORDER BY reg.department;

-- d) P&L lines with no department (should be none for COGS/opex)
SELECT je_id, je_date, account, account_name, debit, credit, memo, created_by
FROM netsuite_reports.journal_entries
WHERE (account LIKE '5%' OR account LIKE '6%') AND account NOT IN ('6900', '6910')
  AND department_id IS NULL;

-- 10  ADDED CONTROLS - account coverage: at least 3 control checks for every balance sheet account.
-- Same conventions as 09_control_checks.sql: each query returns EXCEPTIONS only (empty = control passed);
-- dates are written for the Oct-2026 close and become close-date driven in dbt (dbt/scripts/sync_from_sql.py).

-- ======================================================================= CASH - CUSTOMER DEPOSIT ACCOUNT
-- C-06  Customer deposit account: deposits not swept to operating by the first of the following month
SELECT d.reference, d.posted_date, d.amount, s.posted_date AS swept_date
FROM raw_bank.bank_statement_customer_deposits d
LEFT JOIN raw_bank.bank_statement_customer_deposits s ON s.reference = 'SWP-' || d.reference
WHERE d.reference LIKE 'DEP-%' AND d.posted_date <= DATE '2026-10-31'
  AND (s.posted_date IS NULL OR s.posted_date > DATE '2026-10-31' OR DATEDIFF('month', d.posted_date, s.posted_date) > 1);

-- C-07  Customer deposit account: GL vs bank by reference
WITH g AS (SELECT reference, SUM(debit - credit) AS gl FROM netsuite_reports.journal_entries WHERE account = '1010' AND je_date <= DATE '2026-10-31' GROUP BY 1),
     b AS (SELECT reference, SUM(amount) AS bank FROM raw_bank.bank_statement_customer_deposits WHERE posted_date BETWEEN DATE '2025-01-01' AND DATE '2026-10-31' GROUP BY 1)
SELECT COALESCE(g.reference, b.reference) AS reference, g.gl, b.bank, COALESCE(g.gl, 0) - COALESCE(b.bank, 0) AS difference
FROM g FULL OUTER JOIN b ON g.reference = b.reference
WHERE ABS(COALESCE(g.gl, 0) - COALESCE(b.bank, 0)) > 0.005;

-- ======================================================================= UNBILLED / CONTRACT BALANCES
-- U-03  Usage overage not invoiced within 40 days of the start of the usage month (billing lag)
SELECT customer_name, contract_id, usage_month, usage_amount, billed_date
FROM netsuite_reports.unbilled_schedule
WHERE usage_month < '2026-10'
  AND (billed_date IS NULL OR billed_date > DATE '2026-10-31' OR DATEDIFF('day', CAST(usage_month || '-01' AS DATE), billed_date) > 40);

-- R-03  Contract assets (recognized ahead of billing) on contracts more than 12 months old
WITH b AS (SELECT l.contract_id, SUM(l.amount) AS billed FROM netsuite_reports.ar_invoice_lines l JOIN netsuite_reports.ar_invoices i USING (invoice_id)
           WHERE i.invoice_date <= DATE '2026-10-31' AND l.element NOT IN ('Sales Tax', 'Usage', 'Research Grant Credit') GROUP BY 1),
     r AS (SELECT contract_id, SUM(amount) AS recognized FROM netsuite_reports.revenue_schedule WHERE period <= '2026-10' GROUP BY 1)
SELECT c.contract_id, c.customer_name, c.start_date, r.recognized, COALESCE(b.billed, 0) AS billed, r.recognized - COALESCE(b.billed, 0) AS contract_asset
FROM r JOIN raw_salesforce.contracts c USING (contract_id) LEFT JOIN b USING (contract_id)
WHERE r.recognized - COALESCE(b.billed, 0) > 1000 AND c.start_date < DATE '2025-10-31';

-- R-04  Contract asset / deferred revenue left on contracts that ended before the close
WITH b AS (SELECT l.contract_id, SUM(l.amount) AS billed FROM netsuite_reports.ar_invoice_lines l JOIN netsuite_reports.ar_invoices i USING (invoice_id)
           WHERE i.invoice_date <= DATE '2026-10-31' AND l.element NOT IN ('Sales Tax', 'Usage', 'Research Grant Credit') GROUP BY 1),
     r AS (SELECT contract_id, SUM(amount) AS recognized FROM netsuite_reports.revenue_schedule WHERE period <= '2026-10' GROUP BY 1)
SELECT c.contract_id, c.customer_name, c.current_end_date, COALESCE(r.recognized, 0) - COALESCE(b.billed, 0) AS recognized_less_billed
FROM raw_salesforce.contracts c LEFT JOIN r USING (contract_id) LEFT JOIN b USING (contract_id)
WHERE c.current_end_date < DATE '2026-10-31' AND ABS(COALESCE(r.recognized, 0) - COALESCE(b.billed, 0)) > 1;

-- R-05  Deferred revenue with a debit (negative) balance by customer in the GL
SELECT party AS customer, SUM(debit - credit) AS gl_balance
FROM netsuite_reports.journal_entries WHERE account = '2200' AND je_date <= DATE '2026-10-31'
GROUP BY 1 HAVING SUM(debit - credit) > 1;

-- ======================================================================= INVENTORY
-- I-02  Physical count vs perpetual quantity by SKU
SELECT sku, description, perpetual_qty, physical_count_qty, perpetual_qty - physical_count_qty AS variance_qty,
       (perpetual_qty - physical_count_qty) * unit_cost AS variance_value
FROM close_support.inventory_count_2026_10_31 WHERE perpetual_qty <> physical_count_qty;

-- I-03  Inventory GL vs perpetual records
WITH v AS (SELECT (SELECT SUM(debit - credit) FROM netsuite_reports.journal_entries WHERE account = '1300' AND je_date <= DATE '2026-10-31') AS gl_balance,
                  (SELECT SUM(extended_cost) FROM netsuite_reports.inventory_movements WHERE date <= DATE '2026-10-31') AS perpetual_value)
SELECT gl_balance, perpetual_value, gl_balance - perpetual_value AS difference FROM v WHERE ABS(gl_balance - perpetual_value) > 1;

-- ======================================================================= PREPAIDS
-- P-05  Prepaid GL balance by vendor vs amortization schedule
WITH s AS (SELECT vendor, SUM(total_cost) - SUM(amort) AS remaining FROM (
               SELECT item, vendor, MAX(total_cost) AS total_cost, SUM(CASE WHEN period <= '2026-10' THEN scheduled_amortization ELSE 0 END) AS amort
               FROM netsuite_reports.prepaid_schedule WHERE term_start <= DATE '2026-10-31' GROUP BY 1, 2) x GROUP BY 1),
     g AS (SELECT party AS vendor, SUM(debit - credit) AS gl FROM netsuite_reports.journal_entries WHERE account = '1400' AND je_date <= DATE '2026-10-31' GROUP BY 1)
SELECT COALESCE(g.vendor, s.vendor) AS vendor, g.gl, s.remaining, COALESCE(g.gl, 0) - COALESCE(s.remaining, 0) AS difference
FROM g FULL OUTER JOIN s ON g.vendor = s.vendor
WHERE ABS(COALESCE(g.gl, 0) - COALESCE(s.remaining, 0)) > 1;

-- P-06  Prepaid amortization booked in the close month vs schedule, by expense account
WITH s AS (SELECT CAST(expense_account AS VARCHAR) AS account, SUM(scheduled_amortization) AS scheduled FROM netsuite_reports.prepaid_schedule WHERE period = '2026-10' GROUP BY 1),
     g AS (SELECT account, SUM(debit - credit) AS booked FROM netsuite_reports.journal_entries
           WHERE period = '2026-10' AND reference LIKE 'PPD-%' AND account <> '1400' GROUP BY 1)
SELECT COALESCE(s.account, g.account) AS expense_account, s.scheduled, g.booked, COALESCE(g.booked, 0) - COALESCE(s.scheduled, 0) AS difference
FROM s FULL OUTER JOIN g ON s.account = g.account
WHERE ABS(COALESCE(g.booked, 0) - COALESCE(s.scheduled, 0)) > 1;

-- ======================================================================= INVESTMENTS
-- IV-02  Investments with fair value below carrying amount (impairment assessment)
SELECT holding_id, description, amortized_cost, fair_value, fair_value - amortized_cost AS shortfall
FROM raw_bank.investment_statements WHERE statement_date = DATE '2026-10-31' AND fair_value < amortized_cost - 0.005;

-- IV-03  Investments classified in the wrong account by maturity (within 12 months = short-term)
SELECT h.holding_id, h.maturity_date, g.account AS booked_in,
       CASE WHEN h.maturity_date IS NOT NULL AND h.maturity_date <= DATE '2027-10-31' THEN '1500' ELSE '1800' END AS should_be
FROM raw_bank.investment_statements h
JOIN (SELECT reference, account FROM netsuite_reports.journal_entries WHERE account IN ('1500', '1800') GROUP BY 1, 2) g ON g.reference = h.holding_id
WHERE h.statement_date = DATE '2026-10-31'
  AND g.account <> CASE WHEN h.maturity_date IS NOT NULL AND h.maturity_date <= DATE '2027-10-31' THEN '1500' ELSE '1800' END;

-- IV-04  Investments: GL (1500 + 1800) vs custodian amortized cost
WITH v AS (SELECT (SELECT SUM(debit - credit) FROM netsuite_reports.journal_entries WHERE account IN ('1500', '1800') AND je_date <= DATE '2026-10-31') AS gl_balance,
                  (SELECT SUM(amortized_cost) FROM raw_bank.investment_statements WHERE statement_date = DATE '2026-10-31') AS custodian_amortized_cost)
SELECT gl_balance, custodian_amortized_cost, gl_balance - custodian_amortized_cost AS difference FROM v WHERE ABS(gl_balance - custodian_amortized_cost) > 1;

-- ======================================================================= LOAN RECEIVABLE
-- LN-01  Loan receivable: GL vs principal per amortization schedule
WITH v AS (SELECT (SELECT SUM(debit - credit) FROM netsuite_reports.journal_entries WHERE account = '1600' AND je_date <= DATE '2026-10-31') AS gl_balance,
                  (SELECT ending_principal FROM close_support.loan_amortization_schedule WHERE due_date <= DATE '2026-10-31' ORDER BY payment_no DESC LIMIT 1) AS schedule_principal)
SELECT gl_balance, schedule_principal, gl_balance - schedule_principal AS difference FROM v WHERE ABS(gl_balance - schedule_principal) > 1;

-- LN-02  Scheduled loan payments (2025+) with no principal reduction posted to the loan
SELECT s.loan_id, s.payment_no, s.due_date, s.payment, s.principal
FROM close_support.loan_amortization_schedule s
WHERE s.due_date BETWEEN DATE '2025-01-01' AND DATE '2026-10-31'
  AND NOT EXISTS (SELECT 1 FROM netsuite_reports.journal_entries j WHERE j.account = '1600'
                  AND j.reference = s.loan_id || '-P' || LPAD(CAST(s.payment_no AS VARCHAR), 2, '0'));

-- LN-03  Loan payments posted to an account other than cash, the loan or interest income
SELECT je_id, je_date, account, party, reference, debit - credit AS amount, memo
FROM netsuite_reports.journal_entries WHERE reference LIKE 'LN-%' AND account NOT IN ('1000', '1600', '4100') AND je_date <= DATE '2026-10-31';

-- ======================================================================= FIXED ASSETS
-- F-04  Assets disposed per the register with no disposal entry in the GL (still on the books / depreciating)
SELECT r.asset_id, r.description, r.disposal_date, r.cost, r.gl_account
FROM netsuite_reports.fixed_asset_register r
WHERE r.disposal_date <= DATE '2026-10-31'
  AND NOT EXISTS (SELECT 1 FROM netsuite_reports.journal_entries j WHERE j.account = '6850' AND j.je_date >= r.disposal_date);

-- F-05  Depreciation expense in the close month: GL 6600 vs register (active, in-life assets)
WITH v AS (SELECT (SELECT SUM(debit - credit) FROM netsuite_reports.journal_entries WHERE account = '6600' AND period = '2026-10') AS gl_depreciation,
                  (SELECT SUM(monthly_depreciation) FROM netsuite_reports.fixed_asset_register
                   WHERE in_service_date <= DATE '2026-10-31' AND (disposal_date IS NULL OR disposal_date > DATE '2026-10-31')
                     AND DATEDIFF('month', DATE_TRUNC('month', in_service_date), DATE '2026-10-01') < useful_life_months) AS register_depreciation)
SELECT gl_depreciation, register_depreciation, gl_depreciation - register_depreciation AS difference FROM v WHERE ABS(gl_depreciation - register_depreciation) > 1;

-- F-06  Accumulated depreciation: GL 1750 vs register
WITH v AS (SELECT (SELECT -SUM(debit - credit) FROM netsuite_reports.journal_entries WHERE account = '1750' AND je_date <= DATE '2026-10-31') AS gl_accumulated,
                  (SELECT SUM(monthly_depreciation * LEAST(useful_life_months, DATEDIFF('month', DATE_TRUNC('month', in_service_date), DATE '2026-10-01') + 1))
                   FROM netsuite_reports.fixed_asset_register
                   WHERE in_service_date <= DATE '2026-10-31' AND (disposal_date IS NULL OR disposal_date > DATE '2026-10-31')) AS register_accumulated)
SELECT gl_accumulated, register_accumulated, gl_accumulated - register_accumulated AS difference FROM v WHERE ABS(gl_accumulated - register_accumulated) > 1;

-- F-07  Asset cost by GL account: GL vs register (1700, 1710)
WITH reg AS (SELECT gl_account AS account, SUM(cost) AS cost FROM netsuite_reports.fixed_asset_register
             WHERE in_service_date <= DATE '2026-10-31' AND (disposal_date IS NULL OR disposal_date > DATE '2026-10-31') GROUP BY 1),
     g AS (SELECT account, SUM(debit - credit) AS gl FROM netsuite_reports.journal_entries WHERE account IN ('1700', '1710') AND je_date <= DATE '2026-10-31' GROUP BY 1)
SELECT g.account, g.gl, reg.cost AS register_cost, g.gl - COALESCE(reg.cost, 0) AS difference
FROM g LEFT JOIN reg USING (account) WHERE ABS(g.gl - COALESCE(reg.cost, 0)) > 1;

-- ======================================================================= LEASES
-- L-02  ROU asset and total lease liability: GL vs ASC 842 schedule
WITH v AS (SELECT (SELECT SUM(debit - credit) FROM netsuite_reports.journal_entries WHERE account = '1850' AND je_date <= DATE '2026-10-31') AS gl_rou,
                  (SELECT -SUM(debit - credit) FROM netsuite_reports.journal_entries WHERE account IN ('2400', '2700') AND je_date <= DATE '2026-10-31') AS gl_liability,
                  (SELECT rou_asset_end FROM close_support.lease_schedule WHERE month = '2026-10') AS sched_rou,
                  (SELECT lease_liability_end FROM close_support.lease_schedule WHERE month = '2026-10') AS sched_liability)
SELECT 'ROU asset' AS item, gl_rou AS gl, sched_rou AS schedule, gl_rou - sched_rou AS difference FROM v WHERE ABS(gl_rou - sched_rou) > 1
UNION ALL
SELECT 'Lease liability (2400 + 2700)', gl_liability, sched_liability, gl_liability - sched_liability FROM v WHERE ABS(gl_liability - sched_liability) > 1;

-- L-03  Lease liability split: GL current (2400) vs schedule current portion
WITH v AS (SELECT (SELECT -SUM(debit - credit) FROM netsuite_reports.journal_entries WHERE account = '2400' AND je_date <= DATE '2026-10-31') AS gl_current,
                  (SELECT current_liability_end FROM close_support.lease_schedule WHERE month = '2026-10') AS schedule_current)
SELECT gl_current, schedule_current, gl_current - schedule_current AS difference FROM v WHERE ABS(gl_current - schedule_current) > 1;

-- L-04  Straight-line lease cost in the close month: GL rent (6500) vs ASC 842 schedule
WITH v AS (SELECT (SELECT SUM(debit - credit) FROM netsuite_reports.journal_entries WHERE account = '6500' AND period = '2026-10') AS gl_rent,
                  (SELECT straight_line_lease_cost FROM close_support.lease_schedule WHERE month = '2026-10') AS schedule_cost)
SELECT gl_rent, schedule_cost, gl_rent - schedule_cost AS difference FROM v WHERE ABS(gl_rent - schedule_cost) > 1;

-- ======================================================================= ACCRUALS
-- AC-06  Accruals with a GL balance and no support for the close month (stale / unsupported)
WITH g AS (SELECT account, COALESCE(party, '(no party)') AS party, SUM(debit - credit) AS gl
           FROM netsuite_reports.journal_entries WHERE account IN ('2100', '2120', '2130') AND je_date <= DATE '2026-10-31' GROUP BY 1, 2),
     sup AS (SELECT '2100' AS account, firm AS party FROM raw_vendor_portals.legal_fee_estimates WHERE service_month = '2026-10'
             UNION SELECT '2120', consultant_firm FROM raw_vendor_portals.consulting_timesheets WHERE service_month = '2026-10'
             UNION SELECT '2130', vendor FROM raw_vendor_portals.compute_usage WHERE usage_month = '2026-10')
SELECT g.account, g.party, g.gl FROM g WHERE ABS(g.gl) > 1 AND NOT EXISTS (SELECT 1 FROM sup WHERE sup.account = g.account AND sup.party = g.party);

-- AC-07  Accrual under / (over) stated by more than $10,000 vs month-end support (estimate / timesheets / usage less billed)
WITH billed AS (SELECT vendor, service_period, SUM(amount) AS billed FROM netsuite_reports.ap_bills WHERE gl_posting_date <= DATE '2026-10-31' GROUP BY 1, 2),
     req AS (SELECT '2100' AS account, e.firm AS party, GREATEST(0, e.estimated_fees - COALESCE(b.billed, 0)) AS required
             FROM raw_vendor_portals.legal_fee_estimates e LEFT JOIN billed b ON b.vendor = e.firm AND b.service_period = e.service_month WHERE e.service_month = '2026-10'
             UNION ALL
             SELECT '2120', t.consultant_firm, GREATEST(0, t.amount - COALESCE(b.billed, 0))
             FROM raw_vendor_portals.consulting_timesheets t LEFT JOIN billed b ON b.vendor = t.consultant_firm AND b.service_period = t.service_month WHERE t.service_month = '2026-10'
             UNION ALL
             SELECT '2130', u.vendor, GREATEST(0, SUM(u.usage_cost) - COALESCE(MAX(b.billed), 0))
             FROM raw_vendor_portals.compute_usage u LEFT JOIN billed b ON b.vendor = u.vendor AND b.service_period = u.usage_month
             WHERE u.usage_month = '2026-10' AND u.vendor <> 'Google Cloud' GROUP BY u.vendor),
     g AS (SELECT account, party, -SUM(debit - credit) AS booked FROM netsuite_reports.journal_entries
           WHERE account IN ('2100', '2120', '2130') AND je_date <= DATE '2026-10-31' GROUP BY 1, 2)
SELECT req.account, req.party, req.required, COALESCE(g.booked, 0) AS booked, req.required - COALESCE(g.booked, 0) AS under_over
FROM req LEFT JOIN g ON g.account = req.account AND g.party = req.party
WHERE ABS(req.required - COALESCE(g.booked, 0)) > 10000;

-- AC-08  Prior-month accruals not reversed on day 1 of the close month
SELECT j.account, j.party, j.reference, SUM(j.debit - j.credit) AS amount
FROM netsuite_reports.journal_entries j
WHERE j.account IN ('2100', '2110', '2120', '2130') AND j.reference LIKE 'ACC-%-2026-09'
  AND NOT EXISTS (SELECT 1 FROM netsuite_reports.journal_entries r WHERE r.account = j.account AND r.reference = j.reference || '-REV' AND r.period = '2026-10')
GROUP BY 1, 2, 3;

-- ======================================================================= TAXES
-- X-02  Income tax payments not recorded against income tax payable
SELECT p.payment_date, p.jurisdiction, p.amount, p.description
FROM netsuite_reports.tax_payments p
WHERE p.payment_date <= DATE '2026-10-31'
  AND NOT EXISTS (SELECT 1 FROM netsuite_reports.journal_entries j WHERE j.account = '2300' AND j.reference = 'TAXPMT-' || STRFTIME(p.payment_date, '%Y%m%d'));

-- X-03  Current income tax expense YTD: GL 6900 vs provision workpaper
WITH v AS (SELECT (SELECT SUM(debit - credit) FROM netsuite_reports.journal_entries WHERE account = '6900' AND period BETWEEN '2026-01' AND '2026-10') AS gl_current_tax,
                  (SELECT SUM(current_tax_expense) FROM close_support.tax_provision_workpaper WHERE tax_year = 2026 AND quarter_end <= DATE '2026-10-31') AS provision)
SELECT gl_current_tax, provision, gl_current_tax - provision AS difference FROM v WHERE ABS(gl_current_tax - provision) > 1;

-- T-03  Sales tax billed on invoices vs credited to 2350 in the GL, by quarter
WITH billed AS (SELECT CAST(YEAR(i.invoice_date) AS VARCHAR) || '-Q' || CAST(QUARTER(i.invoice_date) AS VARCHAR) AS qtr, SUM(l.amount) AS billed
                FROM netsuite_reports.ar_invoice_lines l JOIN netsuite_reports.ar_invoices i USING (invoice_id)
                WHERE l.element = 'Sales Tax' AND i.invoice_date BETWEEN DATE '2025-01-01' AND DATE '2026-10-31' GROUP BY 1),
     gl AS (SELECT CAST(YEAR(je_date) AS VARCHAR) || '-Q' || CAST(QUARTER(je_date) AS VARCHAR) AS qtr, -SUM(debit - credit) AS gl_tax
            FROM netsuite_reports.journal_entries WHERE account = '2350' AND source = 'Billing' AND je_date BETWEEN DATE '2025-01-01' AND DATE '2026-10-31' GROUP BY 1)
SELECT COALESCE(billed.qtr, gl.qtr) AS quarter, billed.billed, gl.gl_tax, COALESCE(billed.billed, 0) - COALESCE(gl.gl_tax, 0) AS difference
FROM billed FULL OUTER JOIN gl ON billed.qtr = gl.qtr
WHERE ABS(COALESCE(billed.billed, 0) - COALESCE(gl.gl_tax, 0)) > 1;

-- TX-03  Deferred tax provision entries missing from the GL (by quarter, 2025+)
SELECT tax_year, quarter, deferred_tax_expense
FROM close_support.tax_provision_workpaper w
WHERE w.quarter_end BETWEEN DATE '2025-01-01' AND DATE '2026-10-31'
  AND NOT EXISTS (SELECT 1 FROM netsuite_reports.journal_entries j WHERE j.account = '2600' AND j.reference = 'DTX-' || CAST(w.tax_year AS VARCHAR) || w.quarter);

-- TX-04  Book depreciation in the tax workpaper vs GL depreciation, by quarter (2025+)
WITH g AS (SELECT CAST(YEAR(je_date) AS VARCHAR) || '-Q' || CAST(QUARTER(je_date) AS VARCHAR) AS qtr, SUM(debit - credit) AS gl_dep
           FROM netsuite_reports.journal_entries WHERE account = '6600' AND je_date BETWEEN DATE '2025-01-01' AND DATE '2026-09-30' GROUP BY 1)
SELECT w.tax_year, w.quarter, w.book_depreciation, g.gl_dep, w.book_depreciation - COALESCE(g.gl_dep, 0) AS difference
FROM close_support.tax_provision_workpaper w LEFT JOIN g ON g.qtr = CAST(w.tax_year AS VARCHAR) || '-' || w.quarter
WHERE w.quarter_end BETWEEN DATE '2025-01-01' AND DATE '2026-09-30' AND ABS(w.book_depreciation - COALESCE(g.gl_dep, 0)) > 1;

-- ======================================================================= EQUITY
-- E-02  Stock compensation booked to APIC vs Carta ASC 718 report, by month (2025+)
WITH c AS (SELECT month, SUM(expense) AS carta FROM raw_carta.equity_sbc_expense WHERE month BETWEEN '2025-01' AND '2026-10' GROUP BY 1),
     g AS (SELECT SUBSTR(reference, 5, 7) AS month, -SUM(debit - credit) AS booked FROM netsuite_reports.journal_entries
           WHERE account = '3000' AND reference LIKE 'SBC-%' GROUP BY 1)
SELECT COALESCE(c.month, g.month) AS month, c.carta, g.booked, COALESCE(g.booked, 0) - COALESCE(c.carta, 0) AS difference
FROM c FULL OUTER JOIN g ON c.month = g.month
WHERE ABS(COALESCE(g.booked, 0) - COALESCE(c.carta, 0)) > 0.005;

-- E-03  Option exercise proceeds: Carta vs GL APIC (2025+)
WITH g AS (SELECT je_date, party, -SUM(debit - credit) AS gl_apic FROM netsuite_reports.journal_entries
           WHERE account = '3000' AND reference LIKE 'EX-%' GROUP BY 1, 2)
SELECT e.grant_id, e.employee_name, e.exercise_date, e.cash_received, g.gl_apic
FROM raw_carta.equity_exercises e LEFT JOIN g ON g.je_date = e.exercise_date AND g.party = e.employee_name
WHERE e.exercise_date BETWEEN DATE '2025-01-01' AND DATE '2026-10-31' AND ABS(COALESCE(g.gl_apic, 0) - e.cash_received) > 0.005;

-- E-04  Financing activity: Carta cap table vs GL equity by transaction date (2025+, excluding SBC and option exercises)
WITH c AS (SELECT issue_date AS d, SUM(-shares * price_per_share) AS carta FROM raw_carta.equity_stakeholders
           WHERE issue_date BETWEEN DATE '2025-01-01' AND DATE '2026-10-31' GROUP BY 1),
     g AS (SELECT je_date AS d, SUM(debit - credit) AS gl FROM netsuite_reports.journal_entries
           WHERE account = '3000' AND je_date BETWEEN DATE '2025-01-01' AND DATE '2026-10-31'
             AND COALESCE(reference, '') NOT LIKE 'SBC-%' AND COALESCE(reference, '') NOT LIKE 'EX-%' GROUP BY 1)
SELECT COALESCE(c.d, g.d) AS transaction_date, c.carta, g.gl, COALESCE(g.gl, 0) - COALESCE(c.carta, 0) AS difference
FROM c FULL OUTER JOIN g ON c.d = g.d
WHERE ABS(COALESCE(g.gl, 0) - COALESCE(c.carta, 0)) > 0.005;

-- E-05  Shares issued in Carta in the close month with no cash received by the close (subscription receivable)
SELECT s.stakeholder_name, s.share_class, s.issue_date, s.shares, s.shares * s.price_per_share AS amount
FROM raw_carta.equity_stakeholders s
WHERE s.stakeholder_type = 'Investor' AND s.issue_date BETWEEN DATE '2026-10-01' AND DATE '2026-10-31'
  AND NOT EXISTS (SELECT 1 FROM raw_bank.bank_statement b WHERE b.amount > 0 AND b.posted_date BETWEEN s.issue_date AND DATE '2026-10-31'
                  AND ABS(b.amount - s.shares * s.price_per_share) < 1);

-- E-06  Share repurchases paid but recorded outside equity
SELECT j.je_id, j.je_date, j.account, j.party, j.debit - j.credit AS amount, j.memo
FROM netsuite_reports.journal_entries j
WHERE j.je_date <= DATE '2026-10-31' AND LOWER(j.memo) LIKE '%repurchase%' AND j.account NOT IN ('1000', '3000') AND j.debit > 0;

-- RE-01  Retained earnings roll-forward: opening RE + prior-year net income vs trial balance
WITH v AS (SELECT (SELECT SUM(debit - credit) FROM netsuite_reports.journal_entries WHERE account = '3100' AND je_id = 'JE-OB-20241231')
                    + (SELECT SUM(ending_balance) FROM netsuite_reports.trial_balance_monthly WHERE statement = 'PL' AND period = '2025-12') AS roll_forward,
                  (SELECT ending_balance FROM netsuite_reports.trial_balance_monthly WHERE account = '3100' AND period = '2026-10') AS trial_balance)
SELECT roll_forward, trial_balance, roll_forward - trial_balance AS difference FROM v WHERE ABS(roll_forward - trial_balance) > 1;

-- RE-02  Entries posted directly to retained earnings in the current year
SELECT je_id, je_date, source, created_by, approved_by, debit - credit AS amount, memo
FROM netsuite_reports.journal_entries WHERE account = '3100' AND je_date BETWEEN DATE '2026-01-01' AND DATE '2026-10-31';

-- RE-03  Entries dated in the closed fiscal year (FY2025) but created after the year-end close (mid-January)
SELECT je_id, je_date, account, created_by, created_at, debit - credit AS amount, memo
FROM netsuite_reports.journal_entries
WHERE je_date BETWEEN DATE '2025-01-01' AND DATE '2025-12-31' AND created_at >= TIMESTAMP '2026-01-15 00:00:00';

-- IC-01  Intercompany transactions on only one side at the close (counterparty IC schedule vs US detail by trading partner)
WITH s AS (SELECT entity_id, reference, MAX(document_date) AS document_date, SUM(usd_amount) AS usd_amount FROM entities.ic_schedule
           WHERE line_type = 'Transaction' AND period <= '2026-10' AND global_account IN ('1900', '2900', '2910', '4500', '5900', '7110') GROUP BY 1, 2),
     u AS (SELECT party, reference, MAX(je_date) AS je_date, SUM(CASE WHEN account IN ('1900', '1910', '1950', '2900') THEN debit - credit ELSE 0 END) AS us_amount
           FROM netsuite_reports.journal_entries WHERE source = 'Intercompany' AND je_date <= DATE '2026-10-31' GROUP BY 1, 2)
SELECT 'On the subsidiary schedule only' AS side, s.entity_id AS entity, s.reference, s.document_date AS item_date, s.usd_amount AS amount
FROM s WHERE NOT EXISTS (SELECT 1 FROM u WHERE u.reference = s.reference)
UNION ALL
SELECT 'In the US detail only', u.party, u.reference, u.je_date, u.us_amount
FROM u WHERE NOT EXISTS (SELECT 1 FROM entities.ic_schedule x WHERE x.reference = u.reference AND x.period <= '2026-10');

-- IC-02  Intercompany entries on the subsidiary schedule coded outside the intercompany accounts
SELECT entity_id, period, reference, local_account, local_account_name, global_account, usd_amount, local_amount, description
FROM entities.ic_schedule
WHERE period <= '2026-10' AND line_type <> 'Asset purchase' AND global_account NOT IN ('1900', '1910', '2900', '2910', '3000', '4500', '5900', '7110');

-- IC-03  Subsidiary USD intercompany balances not remeasured at the month-end closing rate (schedule USD vs TB local)
WITH b AS (SELECT entity_id, local_account, MAX(local_account_name) AS account_name, SUM(usd_amount) AS usd_balance
           FROM entities.ic_schedule WHERE period <= '2026-10' AND global_account IN ('1900', '2900', '2910') GROUP BY 1, 2),
     t AS (SELECT entity_id, local_account, ending_balance AS local_balance FROM entities.trial_balance_monthly WHERE period = '2026-10')
SELECT b.entity_id, b.local_account, b.account_name, t.local_balance, b.usd_balance, f.closing_rate,
       ROUND(b.usd_balance / f.closing_rate, 2) AS local_at_closing_rate,
       ROUND(b.usd_balance / f.closing_rate - t.local_balance, 2) AS remeasurement_needed
FROM b JOIN t USING (entity_id, local_account) JOIN entities.entities e USING (entity_id)
JOIN entities.fx_rates f ON f.currency = e.functional_currency AND f.period = '2026-10'
WHERE ABS(b.usd_balance / f.closing_rate - t.local_balance) > 1;

-- IC-04  Investment in subsidiaries (US) vs subsidiary share capital at the historical rate (USD contributed per schedule)
WITH u AS (SELECT party, SUM(debit - credit) AS investment FROM netsuite_reports.journal_entries
           WHERE account = '1950' AND je_date <= DATE '2026-10-31' GROUP BY 1),
     s AS (SELECT e.entity_name, -SUM(x.usd_amount) AS share_capital_usd
           FROM entities.ic_schedule x JOIN entities.entities e USING (entity_id)
           WHERE x.line_type = 'Capital' AND x.period <= '2026-10' GROUP BY 1)
SELECT COALESCE(u.party, s.entity_name) AS subsidiary, u.investment, s.share_capital_usd,
       COALESCE(u.investment, 0) - COALESCE(s.share_capital_usd, 0) AS difference
FROM u FULL OUTER JOIN s ON s.entity_name = u.party
WHERE ABS(COALESCE(u.investment, 0) - COALESCE(s.share_capital_usd, 0)) > 0.005;

-- IC-05  Subsidiary deliverables for the close month received: trial balance (in balance) and intercompany schedule
WITH e AS (SELECT entity_id, entity_name FROM entities.entities WHERE parent_entity_id IS NOT NULL AND parent_entity_id <> ''),
     t AS (SELECT entity_id, COUNT(*) AS accounts, ROUND(SUM(ending_balance), 2) AS out_of_balance
           FROM entities.trial_balance_monthly WHERE period = '2026-10' GROUP BY 1),
     s AS (SELECT entity_id, COUNT(*) AS schedule_lines FROM entities.ic_schedule WHERE period = '2026-10' GROUP BY 1)
SELECT e.entity_id, e.entity_name, t.accounts, t.out_of_balance, s.schedule_lines,
       CASE WHEN t.entity_id IS NULL THEN 'Trial balance not received'
            WHEN s.entity_id IS NULL THEN 'Intercompany schedule not received'
            ELSE 'Trial balance out of balance' END AS issue
FROM e LEFT JOIN t USING (entity_id) LEFT JOIN s USING (entity_id)
WHERE t.entity_id IS NULL OR s.entity_id IS NULL OR ABS(t.out_of_balance) > 0.05;

-- IC-06  Subsidiary intercompany schedule agrees to its trial balance intercompany accounts (local currency)
WITH s AS (SELECT entity_id, local_account, SUM(local_amount) AS schedule_local FROM entities.ic_schedule
           WHERE period <= '2026-10' AND global_account IN ('1900', '1910', '2900', '2910', '3000') GROUP BY 1, 2),
     t AS (SELECT x.entity_id, x.local_account, x.local_account_name, x.ending_balance AS tb_local
           FROM entities.trial_balance_monthly x JOIN entities.chart_of_accounts_local c USING (entity_id, local_account)
           WHERE x.period = '2026-10' AND c.global_account IN ('1900', '1910', '2900', '2910', '3000'))
SELECT t.entity_id, t.local_account, t.local_account_name, t.tb_local, COALESCE(s.schedule_local, 0) AS schedule_local,
       ROUND(t.tb_local - COALESCE(s.schedule_local, 0), 2) AS difference
FROM t LEFT JOIN s USING (entity_id, local_account)
WHERE ABS(t.tb_local - COALESCE(s.schedule_local, 0)) > 0.05;

-- IC-07  Assets bought from an affiliate: fixed-asset register vs the seller's invoices (US 4510) and the buyer's IC schedule
WITH r AS (SELECT invoice_reference, entity_id, transfer_price_usd FROM entities.ic_fixed_assets WHERE acquisition_date <= DATE '2026-10-31'),
     u AS (SELECT reference, -SUM(debit - credit) AS us_invoice FROM netsuite_reports.journal_entries
           WHERE account = '4510' AND je_date <= DATE '2026-10-31' GROUP BY 1),
     s AS (SELECT reference, SUM(usd_amount) AS schedule_usd FROM entities.ic_schedule
           WHERE line_type = 'Asset purchase' AND period <= '2026-10' GROUP BY 1)
SELECT COALESCE(r.invoice_reference, u.reference) AS invoice_reference, r.entity_id, r.transfer_price_usd, u.us_invoice, s.schedule_usd
FROM r FULL OUTER JOIN u ON u.reference = r.invoice_reference LEFT JOIN s ON s.reference = COALESCE(r.invoice_reference, u.reference)
WHERE ABS(COALESCE(r.transfer_price_usd, 0) - COALESCE(u.us_invoice, 0)) > 0.005 OR ABS(COALESCE(r.transfer_price_usd, 0) - COALESCE(s.schedule_usd, 0)) > 0.005;

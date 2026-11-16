-- 05  Build the trial balance and departmental P&L from NetSuite-style tables (ns_*)
-- This is the join pattern you'd use on NetSuite data synced to Snowflake.

-- a) Monthly trial balance (activity) from transactionaccountingline
SELECT ap.periodname, a.acctnumber, a.accountsearchdisplayname, a.accttype,
       ROUND(SUM(COALESCE(tal.debit, 0)), 2)  AS debits,
       ROUND(SUM(COALESCE(tal.credit, 0)), 2) AS credits,
       ROUND(SUM(tal.amount), 2)              AS net_activity
FROM raw_netsuite.transactionaccountingline tal
JOIN raw_netsuite.transaction t        ON t.id = tal.transaction
JOIN raw_netsuite.accountingperiod ap  ON ap.id = t.postingperiod
JOIN raw_netsuite.account a            ON a.id = tal.account
WHERE tal.posting = 'T' AND tal.accountingbook = 1
GROUP BY ap.periodname, ap.startdate, a.acctnumber, a.accountsearchdisplayname, a.accttype
ORDER BY ap.startdate, a.acctnumber;

-- b) Ending balances at 10/31/2026: balance sheet = cumulative, P&L = FY2026 YTD only
SELECT a.acctnumber, a.accountsearchdisplayname,
       ROUND(SUM(tal.amount), 2) AS ending_balance
FROM raw_netsuite.transactionaccountingline tal
JOIN raw_netsuite.transaction t       ON t.id = tal.transaction
JOIN raw_netsuite.accountingperiod ap ON ap.id = t.postingperiod
JOIN raw_netsuite.account a           ON a.id = tal.account
WHERE ap.enddate <= DATE '2026-10-31'
  AND (a.accttype NOT IN ('Income', 'OthIncome', 'COGS', 'Expense', 'OthExpense') OR ap.startdate >= DATE '2026-01-01')
GROUP BY a.acctnumber, a.accountsearchdisplayname
ORDER BY a.acctnumber;

-- c) Departmental P&L: department lives on transactionline, account on transactionaccountingline
SELECT parent.name AS department_category, d.name AS department, a.acctnumber, a.accountsearchdisplayname,
       ROUND(SUM(tal.amount), 0) AS fy2026_ytd
FROM raw_netsuite.transactionaccountingline tal
JOIN raw_netsuite.transactionline tl  ON tl.transaction = tal.transaction AND tl.id = tal.transactionline
JOIN raw_netsuite.transaction t       ON t.id = tal.transaction
JOIN raw_netsuite.accountingperiod ap ON ap.id = t.postingperiod
JOIN raw_netsuite.account a           ON a.id = tal.account
LEFT JOIN raw_netsuite.department d       ON d.id = tl.department
LEFT JOIN raw_netsuite.department parent  ON parent.id = d.parent
WHERE a.accttype IN ('COGS', 'Expense') AND ap.startdate >= DATE '2026-01-01'
GROUP BY parent.name, d.name, a.acctnumber, a.accountsearchdisplayname
ORDER BY 1, 2, 3;

-- d) AP subledger from NetSuite: open vendor balances by vendor
SELECT v.companyname AS vendor, ROUND(SUM(tal.amount), 2) AS ap_balance
FROM raw_netsuite.transactionaccountingline tal
JOIN raw_netsuite.transactionline tl ON tl.transaction = tal.transaction AND tl.id = tal.transactionline
JOIN raw_netsuite.account a          ON a.id = tal.account
JOIN raw_netsuite.vendor v           ON v.id = tl.entity
WHERE a.acctnumber = '2000'
GROUP BY v.companyname
HAVING ABS(SUM(tal.amount)) > 0.005
ORDER BY ap_balance;

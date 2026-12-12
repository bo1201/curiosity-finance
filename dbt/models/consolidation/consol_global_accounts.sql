-- Global chart of accounts used in the consolidation: the US chart (incl. intercompany accounts) plus accounts that
-- only exist in the subsidiaries or at consolidation (CTA, intercompany suspense).
select account, account_name, account_type, statement from {{ source('netsuite_reports', 'chart_of_accounts') }}
union all
select * from (values
    ('1999', 'Intercompany Out-of-Balance (Suspense)', 'Asset', 'BS'),
    ('2910', 'Intercompany Loan Payable', 'Liability', 'BS'),
    ('3200', 'Cumulative Translation Adjustment (OCI)', 'Equity', 'BS'),
    ('5080', 'Cost of Revenue - Datacenter Power & Colocation', 'Cost of Revenue', 'PL'),
    ('5900', 'Cost of Revenue - Intercompany Platform Fees', 'Cost of Revenue', 'PL'),
    ('7110', 'Intercompany Interest Expense', 'Other Expense', 'PL'),
    ('7200', 'Foreign Exchange (Gain) Loss', 'Other Expense', 'PL')
) as t(account, account_name, account_type, statement)
where account not in (select account from {{ source('netsuite_reports', 'chart_of_accounts') }})

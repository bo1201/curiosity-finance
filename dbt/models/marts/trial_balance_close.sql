-- Trial balance at the close date (var close_date): balance sheet cumulative, P&L fiscal-year-to-date.
select
    t.account, t.account_name, t.account_type, t.statement,
    t.beginning_balance, t.debits, t.credits, t.ending_balance
from {{ source('netsuite_reports', 'trial_balance_monthly') }} t
where t.period = '{{ close_period() }}'

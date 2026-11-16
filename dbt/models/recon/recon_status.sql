-- Close status board: every balance sheet account with its GL balance at the close date.
-- Extend it: build a recon_<account> model per account (see recon_1000_cash), then join its
-- balance-per-source here so the board shows GL, subledger, difference and status for the whole balance sheet.
select
    tb.account,
    tb.account_name,
    tb.account_type,
    tb.ending_balance as gl_balance,
    case tb.account
        when '1000' then (select bank_amount from {{ ref('recon_1000_cash') }} where section = '1 SUMMARY')
    end as balance_per_source,
    case tb.account
        when '1000' then 'bank statement'
    end as source,
    case
        when tb.account = '1000' then round(tb.ending_balance - (select bank_amount from {{ ref('recon_1000_cash') }} where section = '1 SUMMARY'), 2)
    end as difference,
    case when tb.account in ('1000') then 'Prepared' else 'Not started' end as status
from {{ ref('trial_balance_close') }} tb
where tb.statement = 'BS' and abs(tb.ending_balance) > 0.005

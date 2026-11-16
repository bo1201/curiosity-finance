-- Worked example: 1000 Cash - Operating, GL vs bank at the close date, with the reconciling items.
-- Pattern for every other recon: balance per GL, balance per source, list the items that explain the difference.
with gl as (
    select coalesce(sum(amount), 0) as gl_balance
    from {{ ref('gl_detail') }}
    where account = '1000' and je_date <= date '{{ close_date() }}'
),
bank as (
    select ending_balance as bank_balance
    from {{ source('raw_bank', 'bank_statement_month_end_balances') }}
    where statement_month = '{{ close_period() }}'
),
gl_items as (
    select reference, min(je_date) as gl_date, round(sum(amount), 2) as gl_amount
    from {{ ref('gl_detail') }}
    where account = '1000' and je_id <> 'JE-OB-20241231' and reference is not null
    group by 1
),
bank_items as (
    select reference, min(posted_date) as bank_date, round(sum(amount), 2) as bank_amount
    from {{ source('raw_bank', 'bank_statement') }}
    group by 1
),
items as (
    select coalesce(g.reference, b.reference) as reference, g.gl_date, g.gl_amount, b.bank_date, b.bank_amount,
           case
               when g.reference is null then 'In bank, not in GL'
               when b.reference is null then 'In GL, not in bank'
               when b.bank_date > date '{{ close_date() }}' and g.gl_date <= date '{{ close_date() }}' then 'Timing - clears after close'
               when abs(coalesce(g.gl_amount, 0) - coalesce(b.bank_amount, 0)) > 0.005 then 'Amount differs'
           end as item_type
    from gl_items g
    full outer join bank_items b on b.reference = g.reference
    where coalesce(g.gl_date, b.bank_date) <= date '{{ close_date() }}'
       or (b.bank_date > date '{{ close_date() }}' and g.gl_date <= date '{{ close_date() }}')
),
opening as (
    -- GL vs bank difference carried in from 12/31/2024 (that year's outstanding items, cleared in early Jan-2025)
    select (select coalesce(sum(amount), 0) from {{ ref('gl_detail') }} where account = '1000' and je_id = 'JE-OB-20241231')
         - (select ending_balance from {{ source('raw_bank', 'bank_statement_month_end_balances') }} where statement_month = '2024-12')
           as difference
),
item_amounts as (
    select null as reference, 'Opening difference at 12/31/2024' as item_type, null as gl_amount, null as bank_amount,
           round(difference, 2) as difference
    from opening
    union all
    select reference, item_type, gl_amount, bank_amount,
           -- effect on (GL balance - bank balance) at the close date
           round(case item_type
                     when 'Timing - clears after close' then gl_amount
                     when 'In bank, not in GL' then -bank_amount
                     when 'In GL, not in bank' then gl_amount
                     else coalesce(gl_amount, 0) - coalesce(bank_amount, 0)
                 end, 2) as difference
    from items
    where item_type is not null
)
select '1 SUMMARY' as section, null as reference, 'GL balance less bank balance' as item_type,
       gl.gl_balance as gl_amount, bank.bank_balance as bank_amount, round(gl.gl_balance - bank.bank_balance, 2) as difference
from gl cross join bank
union all
select '2 ITEM', reference, item_type, gl_amount, bank_amount, difference
from item_amounts
union all
select '3 UNEXPLAINED', null, 'Difference not explained by the items above (should be 0)', null, null,
       round((select gl_balance - bank_balance from gl cross join bank) - (select coalesce(sum(difference), 0) from item_amounts), 2)

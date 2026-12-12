-- Subsidiary trial balances (local currency, as delivered by each provider) at the close, mapped to the global chart and translated to USD (ASC 830 current-rate method):
--   balance sheet at the month-end closing rate; P&L year to date at each month's average rate;
--   share capital at the historical rate (USD contributed); retained earnings at historical (prior years' P&L translated
--   at each month's average rate). The translation difference is the CTA (global 3200), one line per entity.
with ent as (select * from {{ source('entities', 'entities') }}),
coa as (select * from {{ source('entities', 'chart_of_accounts_local') }}),
fx as (select * from {{ source('entities', 'fx_rates') }}),
tb as (select t.*, e.functional_currency as ccy from {{ source('entities', 'trial_balance_monthly') }} t join ent e using (entity_id)),
sch as (select * from {{ source('entities', 'ic_schedule') }} where period <= '{{ close_period() }}'),
close_tb as (select * from tb where period = '{{ close_period() }}'),
pl_usd as (
    select t.entity_id, t.local_account, sum((t.debits - t.credits) * fx.average_rate) as usd
    from tb t join fx on fx.period = t.period and fx.currency = t.ccy
    where t.statement = 'PL' and t.period between '{{ fy_start_period() }}' and '{{ close_period() }}'
    group by 1, 2
),
re_usd as (
    select t.entity_id, sum((t.debits - t.credits) * fx.average_rate) as usd
    from tb t join fx on fx.period = t.period and fx.currency = t.ccy
    where t.statement = 'PL' and t.period < '{{ fy_start_period() }}'
    group by 1
),
cap_usd as (   -- share capital at the historical rate: USD contributed, per the intercompany schedule
    select entity_id, local_account, sum(usd_amount) as usd from sch where line_type = 'Capital' group by 1, 2
),
lines as (
    select t.entity_id, t.ccy as currency, t.local_account, t.local_account_name, c.global_account, c.statement,
           c.account_type, c.translation_rate, t.ending_balance as local_balance,
           case when c.translation_rate = 'Closing' then t.ending_balance * fx.closing_rate
                when c.translation_rate = 'Average' then coalesce(p.usd, 0)
                when c.global_account = '3000' then coalesce(k.usd, 0)
                else coalesce(r.usd, 0) end as usd_balance,
           fx.closing_rate
    from close_tb t
    join coa c using (entity_id, local_account)
    join fx on fx.period = t.period and fx.currency = t.ccy
    left join pl_usd p using (entity_id, local_account)
    left join cap_usd k using (entity_id, local_account)
    left join re_usd r on r.entity_id = t.entity_id
)
select entity_id, currency, local_account, local_account_name, global_account, statement, account_type, translation_rate,
       round(local_balance, 2) as local_balance,
       case when local_balance <> 0 then usd_balance / local_balance end as effective_rate,
       round(usd_balance, 2) as usd_balance
from lines
union all
select entity_id, max(currency), 'CTA', 'Cumulative translation adjustment', '3200', 'BS', 'Equity', 'Plug', 0, null,
       round(-sum(usd_balance), 2)
from lines group by entity_id

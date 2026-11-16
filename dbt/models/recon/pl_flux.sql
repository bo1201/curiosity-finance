-- P&L flux: every P&L account for the close month vs prior month, same month last year, prior 3-month average, YTD vs prior YTD.
-- Amounts in GL sign (debit +, credit -). Policy: explain moves over 25% AND over $25,000.
with tb as (
    select account, account_name, account_type, normal_balance, period,
           ending_balance - beginning_balance as activity, ending_balance
    from {{ source('netsuite_reports', 'trial_balance_monthly') }}
    where statement = 'PL'
),
cur as (select * from tb where period = '{{ close_period() }}'),
f as (
    select c.account, c.account_name, c.account_type, c.normal_balance,
           round(c.activity, 2) as current_month,
           round(pm.activity, 2) as prior_month,
           round(py.activity, 2) as same_month_prior_year,
           round((select avg(t.activity) from tb t where t.account = c.account
                   and t.period in ('{{ period_minus(1) }}', '{{ period_minus(2) }}', '{{ period_minus(3) }}')), 2) as prior_3m_avg,
           round(c.ending_balance, 2) as ytd,
           round(pyy.ending_balance, 2) as prior_ytd
    from cur c
    left join tb pm on pm.account = c.account and pm.period = '{{ period_minus(1) }}'
    left join tb py on py.account = c.account and py.period = '{{ period_minus(12) }}'
    left join tb pyy on pyy.account = c.account and pyy.period = '{{ period_minus(12) }}'
)
select *,
       round(current_month - coalesce(prior_month, 0), 2) as mom_change,
       case when coalesce(prior_month, 0) <> 0 then round((current_month - prior_month) / abs(prior_month), 4) end as mom_change_pct,
       round(current_month - coalesce(same_month_prior_year, 0), 2) as yoy_change,
       case when abs(current_month - coalesce(prior_month, 0)) > 25000
             and (coalesce(prior_month, 0) = 0 or abs(current_month - prior_month) > 0.25 * abs(prior_month))
            then 'Explain - over 25% and $25K' else '' end as flux_flag
from f
order by account

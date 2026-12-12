-- P&L tie-out: close-month GL activity per account vs the independent source for that expense or revenue stream.
-- Amounts in GL sign (debit +, credit -). Accounts without a single independent source are covered by pl_flux.
{% set P = close_period() %}
with gl as (
    select account, account_name, ending_balance - beginning_balance as gl_activity
    from {{ source('netsuite_reports', 'trial_balance_monthly') }}
    where period = '{{ P }}' and statement = 'PL'
),
src as (
    select revenue_account as account, 'Revenue schedule (ASC 606 contract schedule)' as source, -sum(amount) as source_activity
    from {{ source('netsuite_reports', 'revenue_schedule') }} where period = '{{ P }}' and revenue_account <> '4010' group by 1
    union all
    select '4010', 'Revenue schedule (committed usage) + usage overage per unbilled schedule',
           -(select coalesce(sum(amount), 0) from {{ source('netsuite_reports', 'revenue_schedule') }} where period = '{{ P }}' and revenue_account = '4010')
           -(select coalesce(sum(usage_amount), 0) from {{ source('netsuite_reports', 'unbilled_schedule') }} where usage_month = '{{ P }}')
    union all
    select '4090', 'Research grants credited to customers in the month', coalesce(sum(amount), 0)
    from {{ source('netsuite_reports', 'research_grants') }} where strftime(grant_date, '%Y-%m') = '{{ P }}'
    union all
    select case vendor when 'Baseten' then '5000' when 'Anthropic' then '5010' when 'OpenAI' then '5020'
                       when 'Google Cloud' then '5030' when 'Amazon Web Services' then '5040' end,
           'Vendor usage dashboard (' || vendor || ')', sum(usage_cost)
    from {{ source('raw_vendor_portals', 'compute_usage') }} where usage_month = '{{ P }}' group by vendor
    union all
    -- intercompany P&L: the counterparties' intercompany schedules for the month (USD invoice amounts)
    select case s.global_account when '4500' then '6250' when '5900' then '4500' when '7110' then '4110' end,
           'Counterparty intercompany schedules (' || string_agg(distinct s.entity_id, ', ') || ') - invoices in the month',
           -sum(s.usd_amount)
    from {{ source('entities', 'ic_schedule') }} s
    where s.period = '{{ P }}' and s.line_type = 'Transaction' and s.global_account in ('4500', '5900', '7110')
    group by 1
    union all
    select '4510', 'Affiliate fixed-asset register (systems delivered in the month, transfer price)', -coalesce(sum(transfer_price_usd), 0)
    from {{ source('entities', 'ic_fixed_assets') }} where strftime(acquisition_date, '%Y-%m') = '{{ P }}'
    union all
    select expense_account, 'Prepaid schedule amortization', sum(scheduled_amortization)
    from {{ source('netsuite_reports', 'prepaid_schedule') }} where period = '{{ P }}' and expense_account in ('5005', '6400') group by 1
    union all
    select '5007', 'SkyDial vendor statement usage', coalesce(sum(usage), 0)
    from {{ source('raw_vendor_portals', 'vendor_statements_skydial') }} where statement_month = '{{ P }}'
    union all
    select '5050', 'Inventory shipments at cost (perpetual)', -coalesce(sum(extended_cost), 0)
    from {{ source('netsuite_reports', 'inventory_movements') }} where movement_type = 'SHIPMENT' and strftime(date, '%Y-%m') = '{{ P }}'
    union all
    select '5090', 'Partner fee calculation', coalesce(sum(partner_fee), 0)
    from {{ source('raw_partners', 'partner_fee_calculation') }} where period = '{{ P }}'
    union all
    select '6070', 'Carta ASC 718 expense report', coalesce(sum(expense), 0)
    from {{ source('raw_carta', 'equity_sbc_expense') }} where month = '{{ P }}'
    union all
    select '6100', 'Law firm month-end fee estimate', coalesce(sum(estimated_fees), 0)
    from {{ source('raw_vendor_portals', 'legal_fee_estimates') }} where service_month = '{{ P }}'
    union all
    select '6200', 'Consultant timesheets', coalesce(sum(amount), 0)
    from {{ source('raw_vendor_portals', 'consulting_timesheets') }} where service_month = '{{ P }}'
    union all
    select '6500', 'ASC 842 straight-line lease cost', coalesce(sum(straight_line_lease_cost), 0)
    from {{ source('close_support', 'lease_schedule') }} where month = '{{ P }}'
    union all
    select '6600', 'Fixed asset register depreciation (active, in-life assets)', coalesce(sum(monthly_depreciation), 0)
    from {{ source('netsuite_reports', 'fixed_asset_register') }}
    where in_service_date <= date '{{ close_date() }}'
      and (disposal_date is null or disposal_date > date '{{ close_date() }}')
      and date_diff('month', date_trunc('month', in_service_date), date_trunc('month', date '{{ close_date() }}')) < useful_life_months
)
select g.account, g.account_name, s.source,
       round(g.gl_activity, 2) as gl_activity,
       round(s.source_activity, 2) as source_activity,
       round(g.gl_activity - s.source_activity, 2) as difference,
       case when abs(g.gl_activity - s.source_activity) <= 1 then 'Ties'
            when abs(g.gl_activity - s.source_activity) <= 1000 then 'Within $1,000 threshold'
            else 'Investigate' end as status
from gl g join src s on s.account = g.account
order by g.account

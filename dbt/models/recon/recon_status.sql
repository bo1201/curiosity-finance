-- Close status board: every balance sheet account at the close date.
-- GL balance (trial balance) vs balance per source (sum of the SOURCE rows in its recon_<account> model),
-- reconciling items (ITEM rows), and the unexplained difference that should be 0.
-- Policy: investigate unreconciled differences over $1,000.
{% set recons = [
    'recon_1000_cash_operating', 'recon_1010_cash_customer_deposits', 'recon_1100_accounts_receivable',
    'recon_1200_unbilled_receivables', 'recon_1250_2200_contract_balances', 'recon_1300_inventory',
    'recon_1400_prepaid_expenses', 'recon_1450_prepayments_deposits', 'recon_1500_1800_investments',
    'recon_1600_loan_receivable', 'recon_1700_1750_fixed_assets', 'recon_1850_2400_2700_lease', 'recon_1900_2900_intercompany',
    'recon_2000_accounts_payable', 'recon_2010_ramp_card_payable', 'recon_2100_accrued_legal',
    'recon_2110_accrued_wages', 'recon_2115_accrued_benefits', 'recon_2120_accrued_consulting',
    'recon_2130_accrued_compute', 'recon_2150_accrued_partner_fees', 'recon_2250_customer_deposits',
    'recon_2300_income_tax_payable', 'recon_2350_sales_tax_payable', 'recon_2600_deferred_tax',
    'recon_3000_common_stock_apic', 'recon_3100_retained_earnings'] %}
with lines as (
    {% for r in recons %}
    select '{{ r }}' as recon_model, * from {{ ref(r) }}{% if not loop.last %} union all{% endif %}
    {% endfor %}
),
by_acct as (
    select account,
           any_value(recon_model) as recon_model,
           sum(case when section = 'SOURCE' then amount else 0 end) as balance_per_source,
           sum(case when section = 'ITEM' then amount else 0 end) as reconciling_items,
           count(*) filter (where section = 'ITEM') as item_count,
           count(*) filter (where section = 'NOTE') as note_count
    from lines group by 1
)
select
    tb.account, tb.account_name, tb.account_type,
    round(tb.ending_balance, 2) as gl_balance,
    round(coalesce(b.balance_per_source, 0), 2) as balance_per_source,
    round(tb.ending_balance - coalesce(b.balance_per_source, 0), 2) as difference,
    round(coalesce(b.reconciling_items, 0), 2) as reconciling_items,
    round(tb.ending_balance - coalesce(b.balance_per_source, 0) - coalesce(b.reconciling_items, 0), 2) as unexplained,
    coalesce(b.item_count, 0) as item_count,
    coalesce(b.note_count, 0) as note_count,
    b.recon_model,
    case
        when b.account is null then 'No reconciliation'
        when abs(tb.ending_balance - coalesce(b.balance_per_source, 0)) <= 1 then 'Reconciled'
        when abs(tb.ending_balance - coalesce(b.balance_per_source, 0) - coalesce(b.reconciling_items, 0)) <= 1000 then 'Reconciling items - review / adjust'
        else 'Unexplained difference - investigate'
    end as status
from {{ ref('trial_balance_close') }} tb
left join by_acct b on b.account = tb.account
where tb.statement = 'BS'
order by tb.account

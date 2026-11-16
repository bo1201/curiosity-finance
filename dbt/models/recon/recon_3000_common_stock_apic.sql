-- 3000 Common Stock & APIC: equity issued per Carta + option exercise proceeds + cumulative stock-based compensation.
with src_k as (
    select '3000' as account, 'Shares issued' as key, stakeholder_name as party, issue_date as item_date, stakeholder_id as reference,
           share_class || ' - ' || cast(shares as varchar) || ' shares x ' || cast(price_per_share as varchar) as description,
           stakeholder_type as detail, -shares * price_per_share as amount
    from {{ source('raw_carta', 'equity_stakeholders') }}
    where issue_date <= date '{{ close_date() }}'
    union all
    select '3000', 'Option exercises', 'Option holders', max(exercise_date), 'EXERCISES',
           cast(count(*) as varchar) || ' option exercises', 'Cash received', -sum(cash_received)
    from {{ source('raw_carta', 'equity_exercises') }} where exercise_date <= date '{{ close_date() }}'
    union all
    select '3000', 'Stock-based compensation', 'Carta ASC 718', date '{{ close_date() }}', 'SBC',
           'Cumulative ASC 718 expense through ' || '{{ close_period() }}', 'Per Carta expense report', -sum(expense)
    from {{ source('raw_carta', 'equity_sbc_expense') }} where month <= '{{ close_period() }}'
),
gl_sbc as (
    select substr(reference, 5, 7) as month, -sum(amount) as booked
    from ({{ recon_gl(['3000']) }}) where reference like 'SBC-%' group by 1
),
carta as (
    select month, sum(expense) as expense from {{ source('raw_carta', 'equity_sbc_expense') }}
    where month <= '{{ close_period() }}' and month >= '2025-01' group by 1
),
extra_k as (
    select '3000' as account, 'SBC booked differs from Carta ASC 718 report' as item_type, 'SBC-' || coalesce(c.month, g.month) as key,
           'SBC-' || coalesce(c.month, g.month) as reference,
           'Booked ' || cast(round(coalesce(g.booked, 0), 2) as varchar) || ' vs Carta ' || cast(round(coalesce(c.expense, 0), 2) as varchar) as description,
           -(coalesce(g.booked, 0) - coalesce(c.expense, 0)) as amount
    from carta c full outer join gl_sbc g on g.month = c.month
    where abs(coalesce(g.booked, 0) - coalesce(c.expense, 0)) > 0.005
)
{{ recon_output(match=false, extra=true) }}

-- 3000 Common Stock & APIC: Carta cap table by financing round + option exercises + cumulative stock compensation, vs the equity book.
-- Reconciling items by type: shares issued / repurchased in Carta not in the GL, equity issuance costs netted in the GL,
-- option exercises not recorded, SBC booked vs Carta; secondary transfers (no company GL impact) are reviewer notes.
with st as (select * from {{ source('raw_carta', 'equity_stakeholders') }} where issue_date <= date '{{ close_date() }}'),
ex as (select * from {{ source('raw_carta', 'equity_exercises') }} where exercise_date <= date '{{ close_date() }}'),
gl as ({{ recon_gl(['3000']) }}),
src_k as (
    select '3000' as account, share_class as key, stakeholder_name as party, issue_date as item_date, stakeholder_id as reference,
           stakeholder_type || ' - ' || share_class || ' - ' || cast(shares as varchar) || ' shares x ' || cast(price_per_share as varchar) as description,
           stakeholder_type as detail, -shares * price_per_share as amount
    from st
    union all
    select '3000', 'Option exercises', 'Option holders', max(exercise_date), 'EXERCISES-' || cast(year(exercise_date) as varchar),
           cast(count(*) as varchar) || ' option exercises in ' || cast(year(exercise_date) as varchar), 'Cash received', -sum(cash_received)
    from ex group by year(exercise_date)
    union all
    select '3000', 'Stock-based compensation', 'Carta ASC 718', max(cast(month || '-01' as date)), 'SBC-' || substr(month, 1, 4),
           'ASC 718 expense ' || substr(month, 1, 4), 'Per Carta expense report', -sum(expense)
    from {{ source('raw_carta', 'equity_sbc_expense') }} where month <= '{{ close_period() }}'
    group by substr(month, 1, 4)
),
-- financing activity since the GL starts (1/1/2025): Carta vs GL by date, excluding SBC and option exercises
carta_d as (
    select issue_date as d, sum(-shares * price_per_share) as amt,
           string_agg(distinct stakeholder_type, ', ') as types,
           string_agg(stakeholder_name || ' (' || share_class || ')', '; ') as who
    from st where issue_date >= date '2025-01-01' group by 1
),
gl_d as (
    select je_date as d, sum(amount) as amt, string_agg(distinct memo, '; ') as memo, min(reference) as ref
    from gl
    where je_date >= date '2025-01-01' and coalesce(reference, '') not like 'SBC-%' and coalesce(reference, '') not like 'EX-%'
    group by 1
),
gl_sbc as (select substr(reference, 5, 7) as month, -sum(amount) as booked from gl where reference like 'SBC-%' group by 1),
carta_sbc as (
    select month, sum(expense) as expense from {{ source('raw_carta', 'equity_sbc_expense') }}
    where month <= '{{ close_period() }}' and month >= '2025-01' group by 1
),
gl_ex as (select je_date, party, -sum(amount) as booked from gl where reference like 'EX-%' group by 1, 2),
carta_pre as (
    select (select coalesce(sum(-shares * price_per_share), 0) from st where issue_date < date '2025-01-01')
         + (select coalesce(sum(-cash_received), 0) from ex where exercise_date < date '2025-01-01')
         + (select coalesce(sum(-expense), 0) from {{ source('raw_carta', 'equity_sbc_expense') }} where month < '2025-01') as amt
),
extra_k as (
    -- opening balance carried into the GL vs Carta's pre-2025 activity
    select '3000' as account, 'Opening equity 12/31/2024 differs from Carta (pre-GL activity)' as item_type, 'OB-2024' as key,
           'JE-OB-20241231' as reference, 'GL opening balance vs Carta shares issued + exercises + SBC before 2025' as description,
           (select coalesce(sum(amount), 0) from gl where je_id = 'JE-OB-20241231') - (select amt from carta_pre) as amount
    union all
    -- financing rounds, repurchases and issuance costs
    select '3000' as account,
           case when g.d is null and c.types like '%Repurchase%' then 'Share repurchase in Carta not recorded in equity'
                when g.d is null then 'Shares issued in Carta, not recorded in the GL'
                when c.d is null and (lower(g.memo) like '%issuance cost%' or lower(g.memo) like '%legal fee%') then 'Equity issuance costs netted in the GL (Carta shows gross)'
                when c.d is null then 'Equity entry in the GL with no Carta transaction'
                else 'Financing amount differs - Carta vs GL' end as item_type,
           cast(coalesce(c.d, g.d) as varchar) as key,
           coalesce(g.ref, 'CARTA-' || cast(c.d as varchar)) as reference,
           coalesce(c.who, g.memo) as description,
           coalesce(g.amt, 0) - coalesce(c.amt, 0) as amount
    from carta_d c full outer join gl_d g on g.d = c.d
    where abs(coalesce(g.amt, 0) - coalesce(c.amt, 0)) > 0.005
    union all
    -- option exercises in Carta not (fully) recorded in the GL
    select '3000', 'Option exercise in Carta not recorded in the GL', e.grant_id, 'EX-' || e.grant_id,
           e.employee_name || ' exercised ' || cast(e.shares_exercised as varchar) || ' sh on ' || cast(e.exercise_date as varchar),
           -coalesce(g.booked, 0) + e.cash_received
    from ex e left join gl_ex g on g.je_date = e.exercise_date and g.party = e.employee_name
    where e.exercise_date >= date '2025-01-01' and abs(coalesce(g.booked, 0) - e.cash_received) > 0.005
    union all
    -- stock compensation booked vs Carta ASC 718 report
    select '3000', 'SBC booked differs from Carta ASC 718 report', 'SBC-' || coalesce(c.month, g.month), 'SBC-' || coalesce(c.month, g.month),
           'Booked ' || cast(round(coalesce(g.booked, 0), 2) as varchar) || ' vs Carta ' || cast(round(coalesce(c.expense, 0), 2) as varchar),
           -(coalesce(g.booked, 0) - coalesce(c.expense, 0))
    from carta_sbc c full outer join gl_sbc g on g.month = c.month
    where abs(coalesce(g.booked, 0) - coalesce(c.expense, 0)) > 0.005
),
note_k as (
    select '3000' as account, 'Secondary transfer - between shareholders, no company GL impact' as item_type,
           cast(issue_date as varchar) as key, stakeholder_id as reference,
           stakeholder_name || ': ' || cast(shares as varchar) || ' ' || share_class || ' shares' as description,
           shares * price_per_share as amount
    from st where stakeholder_type like 'Secondary transfer%'
)
{{ recon_output(match=false, extra=true, notes=true) }}

-- 1500 Short-term / 1800 Long-term Investments: custodian statement at the close, classified by maturity
-- (within 12 months of the balance sheet date = short-term), at amortized cost.
with st as (
    select * from {{ source('raw_bank', 'investment_statements') }}
    where statement_date = (select max(statement_date) from {{ source('raw_bank', 'investment_statements') }} where statement_date <= date '{{ close_date() }}')
),
src_k as (
    select case when maturity_date is not null and maturity_date <= date '{{ close_date() }}' + interval 12 month then '1500' else '1800' end as account,
           holding_id as key, custodian as party, statement_date as item_date, holding_id as reference,
           description || coalesce(' - matures ' || cast(maturity_date as varchar), '') as description,
           'Fair value ' || cast(fair_value as varchar) as detail,
           amortized_cost as amount
    from st
),
gl_h as (
    select account, case when reference like 'ACR-%' then substr(reference, 5) else reference end as holding_id, sum(amount) as amount
    from ({{ recon_gl(['1500', '1800']) }}) group by 1, 2
),
extra_k as (
    -- booked in one account but classified in the other by maturity: reclass
    select g.account, 'Classification - reclass by maturity' as item_type, s.key, s.reference,
           s.reference || ' booked in ' || g.account || ', belongs in ' || s.account as description, g.amount as amount
    from gl_h g join src_k s on s.reference = g.holding_id where g.account <> s.account
    union all
    select s.account, 'Classification - reclass by maturity', s.key, s.reference,
           s.reference || ' booked in ' || g.account || ', belongs in ' || s.account, -g.amount
    from gl_h g join src_k s on s.reference = g.holding_id where g.account <> s.account
),
note_k as (
    select account, 'Fair value below carrying amount - assess impairment' as item_type, key, reference,
           description || ' / ' || detail as description, cast(substr(detail, 12) as double) - amount as amount
    from src_k where cast(substr(detail, 12) as double) < amount - 0.005
)
{{ recon_output(match=false, extra=true, notes=true) }}

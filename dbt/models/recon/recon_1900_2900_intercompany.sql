-- 1900 Due from Affiliates / 1910 Intercompany Loan Receivable / 1950 Investment in Subsidiaries / 2900 Due to Affiliates:
-- US GL by counterparty vs the counterparty's own books (outside provider trial balance) in USD - receivables and payables
-- at the closing rate, share capital at the historical rate. Reconciling items come from the intercompany reconciliation.
with r as (select * from {{ ref('consol_ic_reconciliation') }} where statement = 'BS'),
ent as (select * from {{ source('entities', 'entities') }}),
src_k as (
    select r.us_account as account, r.entity_id as key, e.entity_name as party, date '{{ close_date() }}' as item_date,
           r.pair_id as reference,
           'Per ' || e.entity_name || ' books: ' || r.sub_account || ' ' || cast(r.sub_local as varchar) || ' ' || e.functional_currency
             || case when r.sub_account = '3000' then ' at the historical rate' else ' at the closing rate' end as description,
           r.description as detail, -r.sub_usd as amount
    from r join ent e using (entity_id) where r.section = 'BALANCE'
),
extra_k as (
    select us_account as account, item_type, reference as key, reference, item_description as description, amount
    from r where section = 'ITEM'
)
{{ recon_output(match=false, extra=true) }}

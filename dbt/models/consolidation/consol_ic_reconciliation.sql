-- Intercompany reconciliation by entity pair at the close, in USD (TB sign: debit +, credit -).
-- Both sides should net to zero. Section BALANCE: one row per pair (US side, subsidiary side, difference).
-- Section ITEM: what explains the difference - recorded by one side only (timing / in transit), subsidiary entry coded
-- outside the intercompany accounts, and USD balances not remeasured at the closing rate.
with ent as (select * from {{ source('entities', 'entities') }}),
coa as (select * from {{ source('entities', 'chart_of_accounts_local') }}),
sub_je as (select j.*, c.global_account, c.statement from {{ source('entities', 'journal_entries') }} j
           join coa c using (entity_id, local_account) where j.je_date <= date '{{ close_date() }}'),
us_je as (select j.*, e.entity_id from {{ source('netsuite_reports', 'journal_entries') }} j
          join ent e on e.entity_name = j.party where j.je_date <= date '{{ close_date() }}'),
pairs as (
    select * from (values
        ('TW-TRADE', 1, 'TW01', 'Intercompany balance - R&D services (cost plus 8%)', '2900', '1900', 'BS'),
        ('TW-INVEST', 2, 'TW01', 'Investment in subsidiary vs share capital', '1950', '3000', 'BS'),
        ('TW-PL', 3, 'TW01', 'R&D service fees (US) vs service revenue (TW), YTD', '6250', '4500', 'PL'),
        ('EU-TRADE', 4, 'EU01', 'Intercompany balance - platform fees and loan interest', '1900', '2900', 'BS'),
        ('EU-LOAN', 5, 'EU01', 'Intercompany loan', '1910', '2910', 'BS'),
        ('EU-INVEST', 6, 'EU01', 'Investment in subsidiary vs share capital', '1950', '3000', 'BS'),
        ('EU-FEES', 7, 'EU01', 'Platform fees: revenue (US) vs cost of revenue (EU), YTD', '4500', '5900', 'PL'),
        ('EU-INT', 8, 'EU01', 'Loan interest: income (US) vs expense (EU), YTD', '4110', '7110', 'PL')
    ) as t(pair_id, sort, entity_id, description, us_account, sub_account, statement)
),
in_period as (
    select p.*, j.* exclude (entity_id)
    from pairs p join us_je j on j.entity_id = p.entity_id and j.account = p.us_account
    where p.statement = 'BS' or j.je_date >= date '{{ fy_start() }}'
),
us_side as (select pair_id, sum(debit - credit) as us_usd from in_period group by 1),
sub_side as (
    select p.pair_id, sum(t.usd_balance) as sub_usd, sum(t.local_balance) as sub_local
    from pairs p join {{ ref('consol_entity_tb') }} t on t.entity_id = p.entity_id and t.global_account = p.sub_account
    group by 1
),
bal as (
    select p.*, coalesce(u.us_usd, 0) as us_usd, coalesce(s.sub_usd, 0) as sub_usd, coalesce(s.sub_local, 0) as sub_local
    from pairs p left join us_side u using (pair_id) left join sub_side s using (pair_id)
),
sub_lines as (
    select p.pair_id, j.* exclude (entity_id, global_account, statement)
    from pairs p join sub_je j on j.entity_id = p.entity_id and j.global_account = p.sub_account
    where p.statement = 'BS' or j.je_date >= date '{{ fy_start() }}'
),
items as (
    -- recorded by the subsidiary, not (yet) by the US parent
    select pair_id, 'Recorded by the subsidiary, not by the US parent (timing)' as item_type, reference,
           max(memo) || ' (' || cast(max(je_date) as varchar) || ')' as description, sum(cast(txn_amount as double)) as amount
    from sub_lines s
    where reference like 'IC-%' and txn_currency = 'USD'
      and not exists (select 1 from us_je u where u.reference = s.reference)
    group by 1, 2, 3
    union all
    -- recorded by the US parent, not (yet) by the subsidiary
    select pair_id, 'Recorded by the US parent, not by the subsidiary (cash in transit)', reference,
           max(memo) || ' (' || cast(max(je_date) as varchar) || ')', sum(debit - credit)
    from in_period u
    where not exists (select 1 from sub_je s where s.reference = u.reference)
    group by 1, 2, 3
    union all
    -- subsidiary booked an intercompany transaction to a non-intercompany balance sheet account
    select p.pair_id, 'Subsidiary coded the intercompany entry outside the intercompany account', j.reference,
           j.memo || ' - booked to ' || j.local_account || ' ' || j.local_account_name, -cast(j.txn_amount as double)
    from sub_je j join pairs p on p.entity_id = j.entity_id and p.pair_id like '%-TRADE'
    where j.reference like 'IC-%' and j.txn_currency = 'USD' and j.statement = 'BS'
      and j.global_account not in ('1000', '1900', '1910', '2900', '2910', '3000')
    union all
    -- USD-denominated balance carried at a rate other than the closing rate (not remeasured)
    select b.pair_id, 'USD balance not remeasured at the closing rate (FX)', 'FX-' || b.pair_id,
           'Translated ' || cast(round(b.sub_usd, 2) as varchar) || ' vs USD sub-ledger ' || cast(round(l.usd, 2) as varchar),
           b.sub_usd - l.usd
    from bal b
    join (select pair_id, sum(cast(txn_amount as double)) as usd from sub_lines where txn_currency = 'USD' group by 1) l using (pair_id)
    where b.statement = 'BS' and b.sub_account <> '3000' and abs(b.sub_usd - l.usd) > 0.50
)
select b.pair_id, b.sort, b.entity_id, b.description, b.statement, b.us_account, b.sub_account, 'BALANCE' as section,
       cast(null as varchar) as item_type, cast(null as varchar) as reference, cast(null as varchar) as item_description,
       round(b.us_usd, 2) as us_usd, round(b.sub_usd, 2) as sub_usd, round(b.sub_local, 2) as sub_local,
       round(b.us_usd + b.sub_usd, 2) as amount
from bal b
union all
select b.pair_id, b.sort, b.entity_id, b.description, b.statement, b.us_account, b.sub_account, 'ITEM', i.item_type,
       i.reference, i.description, null, null, null, round(i.amount, 2)
from items i join bal b using (pair_id)
where abs(i.amount) > 0.005

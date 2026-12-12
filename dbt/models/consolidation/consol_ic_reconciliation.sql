-- Intercompany reconciliation by entity pair at the close, in USD (TB sign: debit +, credit -).
-- US side: NetSuite intercompany detail by trading partner. Counterparty side: its local trial balance translated
-- (consol_entity_tb) and its intercompany schedule. Both sides should net to zero.
-- Section BALANCE: one row per pair. Section ITEM: what explains the difference - on one side's detail only
-- (timing / in transit), on the counterparty schedule but coded outside its intercompany accounts, and USD balances
-- not remeasured at the closing rate (schedule USD vs TB local at the closing rate).
with sch as (select * from {{ source('entities', 'ic_schedule') }}
             where period <= '{{ close_period() }}' and (global_account in ('1900', '1910', '2900', '2910', '3000', '1100', '2000') or period >= '{{ fy_start_period() }}')),
us as (select * from {{ ref('us_ic_detail_by_partner') }}),
pairs as (
    select * from (values
        ('CA-TRADE', 1, 'CA01', 'Intercompany balance - software R&D (cost plus 10%)', '2900', '1900', 'BS'),
        ('CA-INVEST', 2, 'CA01', 'Investment in subsidiary vs share capital', '1950', '3000', 'BS'),
        ('CA-PL', 3, 'CA01', 'R&D fees (US) vs service revenue (CA), YTD', '6250', '4500', 'PL'),
        ('IN-TRADE', 4, 'IN01', 'Intercompany balance - engineering and shared services (cost plus 15%)', '2900', '1900', 'BS'),
        ('IN-INVEST', 5, 'IN01', 'Investment in subsidiary vs share capital', '1950', '3000', 'BS'),
        ('IN-PL', 6, 'IN01', 'Service fees (US) vs service revenue (IN), YTD', '6250', '4500', 'PL'),
        ('EU-TRADE', 7, 'EU01', 'Intercompany balance - systems, platform fees and loan interest', '1900', '2900', 'BS'),
        ('EU-LOAN', 8, 'EU01', 'Intercompany loan (Paris datacenter)', '1910', '2910', 'BS'),
        ('EU-INVEST', 9, 'EU01', 'Investment in subsidiary vs share capital', '1950', '3000', 'BS'),
        ('EU-FEES', 10, 'EU01', 'Platform fees: revenue (US) vs cost of revenue (EU), YTD', '4500', '5900', 'PL'),
        ('EU-INT', 11, 'EU01', 'Loan interest: income (US) vs expense (EU), YTD', '4110', '7110', 'PL')
    ) as t(pair_id, sort, entity_id, description, us_account, sub_account, statement)
),
us_lines as (select p.pair_id, u.* from pairs p join us u on u.trading_partner = p.entity_id and u.account = p.us_account),
sub_lines as (select p.pair_id, s.* exclude (entity_id) from pairs p join sch s on s.entity_id = p.entity_id and s.global_account = p.sub_account
              where p.statement = 'BS' or s.period >= '{{ fy_start_period() }}'),
us_side as (select pair_id, sum(amount) as us_usd from us_lines group by 1),
sub_side as (
    select p.pair_id, sum(t.usd_balance) as sub_usd, sum(t.local_balance) as sub_local
    from pairs p join {{ ref('consol_entity_tb') }} t on t.entity_id = p.entity_id and t.global_account = p.sub_account
    group by 1
),
bal as (
    select p.*, coalesce(u.us_usd, 0) as us_usd, coalesce(s.sub_usd, 0) as sub_usd, coalesce(s.sub_local, 0) as sub_local
    from pairs p left join us_side u using (pair_id) left join sub_side s using (pair_id)
),
items as (
    -- on the counterparty's schedule, not in the US detail
    select pair_id, 'Recorded by the subsidiary, not by the US parent (timing)' as item_type, reference,
           max(description) || ' (' || cast(max(document_date) as varchar) || ')' as description, sum(usd_amount) as amount
    from sub_lines s
    where line_type = 'Transaction' and not exists (select 1 from us u where u.reference = s.reference)
    group by 1, 2, 3
    union all
    -- in the US detail, not on the counterparty's schedule
    select pair_id, 'Recorded by the US parent, not by the subsidiary (cash in transit)', reference,
           max(description) || ' (' || cast(max(je_date) as varchar) || ')', sum(amount)
    from us_lines u
    where not exists (select 1 from sch s where s.reference = u.reference)
    group by 1, 2, 3
    union all
    -- on the counterparty's schedule but coded to a non-intercompany balance sheet account
    select p.pair_id, 'Subsidiary coded the intercompany entry outside the intercompany account', s.reference,
           s.description || ' - booked to ' || s.local_account || ' ' || s.local_account_name, -s.usd_amount
    from sch s join pairs p on p.entity_id = s.entity_id and p.pair_id like '%-TRADE'
    where s.line_type <> 'Asset purchase' and s.global_account not in ('1900', '1910', '2900', '2910', '3000', '4500', '5900', '7110')
    union all
    -- USD balance carried at a rate other than the closing rate: TB translated vs schedule USD
    select b.pair_id, 'USD balance not remeasured at the closing rate (FX)', 'FX-' || b.pair_id,
           'Translated ' || cast(round(b.sub_usd, 2) as varchar) || ' vs USD per schedule ' || cast(round(l.usd, 2) as varchar),
           b.sub_usd - l.usd
    from bal b join (select pair_id, sum(usd_amount) as usd from sub_lines group by 1) l using (pair_id)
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

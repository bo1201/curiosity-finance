-- Consolidation entries at the close (USD, TB sign). For each intercompany pair: reverse the US side and the
-- subsidiary side; whatever does not offset goes to 1999 Intercompany Out-of-Balance until the entities correct it.
-- Cash in transit is a consolidation adjustment (cash reclassed out of suspense).
with r as (select * from {{ ref('consol_ic_reconciliation') }}),
bal as (select * from r where section = 'BALANCE')
select 'ELIM-' || pair_id as entry_id, sort, pair_id, 'Eliminate ' || lower(description) as description, 'US00' as entity_id, us_account as account, -us_usd as amount from bal
union all
select 'ELIM-' || pair_id, sort, pair_id, 'Eliminate ' || lower(description), entity_id, sub_account, -sub_usd from bal
union all
select 'ELIM-' || pair_id, sort, pair_id, 'Difference to intercompany suspense', 'CONSOL', '1999', us_usd + sub_usd from bal
where abs(us_usd + sub_usd) > 0.005
union all
select 'ADJ-' || pair_id || '-' || reference, 10 + sort, pair_id, 'Cash in transit ' || reference || ' (received by the subsidiary after the close)',
       'CONSOL', a.account, a.sign * amount
from r cross join (values ('1000', 1), ('1999', -1)) as a(account, sign)
where section = 'ITEM' and item_type like '%cash in transit%'
union all
-- unrealized profit on systems sold to Europe (USD, seller's margin)
select 'UPE-' || asset_id, 20, 'EU-SYSTEMS', 'Unrealized profit - ' || description || ': ' || x.what, x.entity, x.account, x.amount
from {{ ref('consol_unrealized_profit') }} u
cross join lateral (values
    ('Eliminate intercompany revenue (sold this year)', 'US00', '4510', case when u.sold_this_year then u.transfer_price_usd else 0 end),
    ('Eliminate intercompany cost of systems (sold this year)', 'US00', '5056', case when u.sold_this_year then -u.us_cost else 0 end),
    ('Prior-year margin in opening retained earnings', 'CONSOL', '3100', case when u.sold_this_year then 0 else u.markup end),
    ('Markup out of fixed assets', 'EU01', '1700', -u.markup),
    ('Reverse depreciation on the markup - accumulated depreciation', 'EU01', '1750', u.markup_depreciation_prior + u.markup_depreciation_this_year),
    ('Reverse depreciation on the markup - this year', 'EU01', '6600', -u.markup_depreciation_this_year),
    ('Reverse depreciation on the markup - prior years', 'CONSOL', '3100', -u.markup_depreciation_prior)
) as x(what, entity, account, amount)
where abs(x.amount) > 0.005

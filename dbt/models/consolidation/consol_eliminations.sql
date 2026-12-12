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

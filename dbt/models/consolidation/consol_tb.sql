-- Consolidated trial balance at the close (USD, TB sign): US parent, subsidiaries translated, CTA, eliminations.
with us as (
    select 'US00' as entity_id, account, ending_balance as usd from {{ ref('trial_balance_close') }}
),
subs as (select entity_id, global_account as account, sum(usd_balance) as usd from {{ ref('consol_entity_tb') }} group by 1, 2),
elim as (select 'ELIM' as entity_id, account, sum(amount) as usd from {{ ref('consol_eliminations') }} group by 2),
allx as (select * from us union all select * from subs union all select * from elim)
select a.account, g.account_name, g.account_type, g.statement,
       round(sum(case when entity_id = 'US00' then usd else 0 end), 2) as us00,
       round(sum(case when entity_id = 'CA01' then usd else 0 end), 2) as ca01,
       round(sum(case when entity_id = 'IN01' then usd else 0 end), 2) as in01,
       round(sum(case when entity_id = 'EU01' then usd else 0 end), 2) as eu01,
       round(sum(case when entity_id = 'ELIM' then usd else 0 end), 2) as eliminations,
       round(sum(usd), 2) as consolidated
from allx a join {{ ref('consol_global_accounts') }} g using (account)
group by 1, 2, 3, 4
having sum(abs(usd)) > 0.005
order by 1

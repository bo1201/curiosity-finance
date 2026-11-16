{#
  Shared output for every balance sheet reconciliation (recon_<account> models).

  The calling model defines these CTEs (amounts in GL sign: debit +, credit -):
    src_k(account, key, party, item_date, reference, description, detail, amount)
        the independent support, one row per subledger item; its total is the balance per source
    gl_k(account, key, amount)                       -- only when match=true
        GL lines at the close date, keyed the same way as src_k (customer, vendor, holding, reference ...)
        (src_match names a different CTE to match against, e.g. when two accounts are matched together)
    extra_k(account, item_type, key, reference, description, amount)   -- only when extra=true
        reconciling items the model identifies itself (timing items, reclasses ...)
    note_k(account, item_type, key, reference, description, amount)    -- only when notes=true
        findings for the reviewer that do not change the balance (aging, overbilling ...); section NOTE

  Output: one row per support item (section SOURCE), reconciling item (ITEM), reviewer note (NOTE) and, for matched
  recons, the GL balance per key it was matched against (GL).
  For each account:  GL balance - SOURCE total - ITEM total = unexplained difference (should be 0).
  ITEM amounts are the effect on (GL - source).
#}
{% macro recon_output(match=true, extra=false, notes=false, src_match='src_k') %}
{% if match %}
, recon_gl_tot as (select account, key, sum(amount) as amount from gl_k group by 1, 2)
, recon_src_tot as (select account, key, sum(amount) as amount from {{ src_match }} group by 1, 2)
, recon_breaks as (
    select coalesce(g.account, s.account) as account,
           coalesce(g.key, s.key) as key,
           coalesce(g.amount, 0) as gl_amount,
           coalesce(s.amount, 0) as src_amount
    from recon_gl_tot g
    full outer join recon_src_tot s on g.account = s.account and g.key is not distinct from s.key
    where abs(coalesce(g.amount, 0) - coalesce(s.amount, 0)) > 0.005
)
{% endif %}
select cast(account as varchar) as account, 'SOURCE' as section, 'Support' as item_type,
       cast(key as varchar) as key, cast(party as varchar) as party, cast(item_date as date) as item_date,
       cast(reference as varchar) as reference, cast(description as varchar) as description,
       cast(detail as varchar) as detail, round(amount, 2) as amount
from src_k
where abs(amount) > 0.005
{% if match %}
union all
select account, 'ITEM',
       case when abs(src_amount) <= 0.005 then 'In GL, not in support'
            when abs(gl_amount) <= 0.005 then 'In support, not in GL'
            else 'GL and support differ' end,
       key, key, cast(null as date), cast(null as varchar),
       'GL ' || cast(round(gl_amount, 2) as varchar) || ' vs support ' || cast(round(src_amount, 2) as varchar),
       cast(null as varchar), round(gl_amount - src_amount, 2)
from recon_breaks
union all
-- the GL side of the match (section GL), so the workbook can rebuild every break with formulas
select account, 'GL', 'GL balance by key', key, key, cast(null as date), cast(null as varchar), 'GL balance',
       cast(null as varchar), round(amount, 2)
from recon_gl_tot
where abs(amount) > 0.005
{% endif %}
{% if extra %}
union all
select cast(account as varchar), 'ITEM', item_type, cast(key as varchar), cast(key as varchar), cast(null as date),
       cast(reference as varchar), cast(description as varchar), cast(null as varchar), round(amount, 2)
from extra_k
where abs(amount) > 0.005
{% endif %}
{% if notes %}
union all
select cast(account as varchar), 'NOTE', item_type, cast(key as varchar), cast(key as varchar), cast(null as date),
       cast(reference as varchar), cast(description as varchar), cast(null as varchar), round(amount, 2)
from note_k
{% endif %}
{% endmacro %}


{# GL lines for some accounts at the close date, as a CTE body. #}
{% macro recon_gl(accounts) -%}
    select * from {{ ref('gl_detail') }}
    where je_date <= date '{{ close_date() }}' and account in ({% for a in accounts %}'{{ a }}'{% if not loop.last %}, {% endif %}{% endfor %})
{%- endmacro %}

-- 1400 Prepaid Expenses: prepaid schedule (cost less amortization through the close) by vendor.
with sched as (select * from {{ source('netsuite_reports', 'prepaid_schedule') }}),
items as (
    select item, vendor, bill_id, term_start, term_end, max(total_cost) as total_cost,
           sum(case when period <= '{{ close_period() }}' then scheduled_amortization else 0 end) as amortized
    from sched group by 1, 2, 3, 4, 5
),
src_k as (
    select '1400' as account, vendor as key, vendor as party, term_start as item_date, bill_id as reference,
           item || ' (' || cast(term_start as varchar) || ' to ' || cast(term_end as varchar) || ')' as description,
           case when term_end <= date '{{ close_date() }}' then 'Service period ended' else 'Amortizing' end as detail,
           total_cost - amortized as amount
    from items
    where term_start <= date '{{ close_date() }}'
),
gl_k as (select account, coalesce(party, '(no party)') as key, amount from ({{ recon_gl(['1400']) }}))
{{ recon_output() }}

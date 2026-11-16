-- 1200 Unbilled Receivables: usage overage consumed but not yet invoiced at the close date.
with src_k as (
    select '1200' as account, customer_name as key, customer_name as party, cast(null as date) as item_date,
           contract_id as reference, 'Usage ' || usage_month || ' (' || product_id || ')' as description,
           case when billed_date is null then 'Not billed' else 'Billed ' || cast(billed_date as varchar) end as detail,
           usage_amount as amount
    from {{ source('netsuite_reports', 'unbilled_schedule') }}
    where usage_month <= '{{ close_period() }}' and (billed_date is null or billed_date > date '{{ close_date() }}')
),
gl_k as (select account, coalesce(party, '(no party)') as key, amount from ({{ recon_gl(['1200']) }}))
{{ recon_output() }}

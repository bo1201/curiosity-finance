-- 2350 Sales Tax Payable: per sales tax returns, tax collected per billing less tax paid with returns filed by the close;
-- periods with no return yet use the tax billed on invoices (by customer ship-to state).
with ret as (select * from {{ source('netsuite_reports', 'sales_tax_returns') }}),
billed as (
    select c.ship_to_state as state, cast(year(i.invoice_date) as varchar) || '-Q' || cast(quarter(i.invoice_date) as varchar) as period,
           sum(l.amount) as billed
    from {{ source('netsuite_reports', 'ar_invoice_lines') }} l
    join {{ source('netsuite_reports', 'ar_invoices') }} i using (invoice_id)
    join {{ source('netsuite_reports', 'customers') }} c on c.customer_id = i.customer_id
    where l.element = 'Sales Tax' and i.invoice_date <= date '{{ close_date() }}'
    group by 1, 2
),
src_k as (
    select '2350' as account, state || ' ' || period as key, agency as party, filed_date as item_date, state || '-' || period as reference,
           'Collected per billing ' || cast(tax_collected_per_billing as varchar) || ', reported ' || coalesce(cast(tax_reported_on_return as varchar), '-')
             || ', paid ' || coalesce(cast(case when filed_date <= date '{{ close_date() }}' then tax_paid end as varchar), '0') as description,
           status as detail,
           -(tax_collected_per_billing - coalesce(case when filed_date <= date '{{ close_date() }}' then tax_paid end, 0)) as amount
    from ret
    union all
    select '2350', b.state || ' ' || b.period, b.state, cast(null as date), b.state || '-' || b.period,
           'Billed on invoices ' || cast(round(b.billed, 2) as varchar) || ' (no return yet)', 'Not yet filed', -b.billed
    from billed b
    where not exists (select 1 from ret r where r.state = b.state and r.period = b.period)
),
note_k as (
    select '2350' as account, 'Return under-reported vs billing' as item_type, state || ' ' || period as key, state || '-' || period as reference,
           'Reported ' || cast(tax_reported_on_return as varchar) || ' vs collected ' || cast(tax_collected_per_billing as varchar) as description,
           tax_collected_per_billing - tax_reported_on_return as amount
    from ret where tax_reported_on_return is not null and abs(tax_collected_per_billing - tax_reported_on_return) > 0.005
)
{{ recon_output(match=false, notes=true) }}

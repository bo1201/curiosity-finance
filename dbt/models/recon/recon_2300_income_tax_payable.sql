-- 2300 Income Tax Payable: current tax per the provision workpaper less tax payments made.
with prov as (
    select * from {{ source('close_support', 'tax_provision_workpaper') }} where quarter_end <= date '{{ close_date() }}'
),
pays as (select * from {{ source('netsuite_reports', 'tax_payments') }} where payment_date <= date '{{ close_date() }}'),
src_k as (
    select '2300' as account, 'Provision' as key, 'IRS & CA Franchise Tax Board' as party, quarter_end as item_date,
           'TAX-' || cast(tax_year as varchar) || quarter as reference, 'Current tax expense ' || cast(tax_year as varchar) || ' ' || quarter as description,
           null as detail, -current_tax_expense as amount
    from prov
    union all
    select '2300', 'Payments', 'IRS & CA Franchise Tax Board', payment_date, 'TAXPMT-' || strftime(payment_date, '%Y%m%d'),
           'Tax payment - ' || description, jurisdiction, amount
    from pays
),
gl as ({{ recon_gl(['2300']) }}),
extra_k as (
    select '2300' as account, 'Tax payment not booked to 2300' as item_type, 'TAXPMT-' || strftime(p.payment_date, '%Y%m%d') as key,
           'TAXPMT-' || strftime(p.payment_date, '%Y%m%d') as reference, p.description || ' paid ' || cast(p.payment_date as varchar) as description,
           -p.amount as amount
    from pays p
    where not exists (select 1 from gl g where g.reference = 'TAXPMT-' || strftime(p.payment_date, '%Y%m%d'))
)
{{ recon_output(match=false, extra=true) }}

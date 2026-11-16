-- 2600 Deferred Income Tax Liability: cumulative deferred tax expense per the provision workpaper.
with src_k as (
    select '2600' as account, 'Provision' as key, 'IRS & CA Franchise Tax Board' as party, quarter_end as item_date,
           'DTX-' || cast(tax_year as varchar) || quarter as reference,
           'Deferred tax ' || cast(tax_year as varchar) || ' ' || quarter || ' (temporary difference ' || cast(temporary_difference as varchar) || ' x ' || cast(statutory_rate as varchar) || ')' as description,
           null as detail, -deferred_tax_expense as amount
    from {{ source('close_support', 'tax_provision_workpaper') }}
    where quarter_end <= date '{{ close_date() }}'
),
gl as ({{ recon_gl(['2600']) }}),
extra_k as (
    select '2600' as account, 'Provision entry not booked' as item_type, reference as key, reference,
           description as description, -amount as amount
    from src_k s
    where item_date >= date '2025-01-01' and not exists (select 1 from gl g where g.reference = s.reference)
)
{{ recon_output(match=false, extra=true) }}

-- 2100 Accrued Legal: law firm month-end estimate less fees already billed for the month.
with src_k as (
    select '2100' as account, e.firm as key, e.firm as party, e.estimate_received_date as item_date,
           'EST-' || e.service_month as reference, 'Fee estimate ' || e.service_month || ' - ' || e.matter as description,
           'Estimate ' || cast(e.estimated_fees as varchar) || ', billed ' || cast(coalesce(b.billed, 0) as varchar) as detail,
           -greatest(0, e.estimated_fees - coalesce(b.billed, 0)) as amount
    from {{ source('raw_vendor_portals', 'legal_fee_estimates') }} e
    left join (select vendor, service_period, sum(amount) as billed from {{ source('netsuite_reports', 'ap_bills') }}
                where gl_posting_date <= date '{{ close_date() }}' and gl_account in ('6100') group by 1, 2) b on b.vendor = e.firm and b.service_period = e.service_month
    where e.service_month = '{{ close_period() }}'
),
gl_k as (select account, coalesce(party, '(no party)') as key, amount from ({{ recon_gl(['2100']) }}))
{{ recon_output() }}

-- 2150 Accrued Partner Fees: revenue-share fees per the partner fee calculation, less partner statements billed.
with fees as (
    select a.partner_name, sum(f.partner_fee) as fees
    from {{ source('raw_partners', 'partner_fee_calculation') }} f
    join {{ source('raw_partners', 'partner_agreements') }} a using (partner_id)
    where f.period <= '{{ close_period() }}'
    group by 1
),
billed as (
    select vendor, sum(amount) as billed from {{ source('netsuite_reports', 'ap_bills') }}
    where gl_account = '2150' and gl_posting_date <= date '{{ close_date() }}' group by 1
),
src_k as (
    select '2150' as account, coalesce(f.partner_name, b.vendor) as key, coalesce(f.partner_name, b.vendor) as party, date '{{ close_date() }}' as item_date,
           'PARTNER-FEES' as reference, 'Fees per calculation less partner statements billed' as description,
           'Fees ' || cast(round(coalesce(f.fees, 0), 2) as varchar) || ', billed ' || cast(round(coalesce(b.billed, 0), 2) as varchar) as detail,
           -(coalesce(f.fees, 0) - coalesce(b.billed, 0)) as amount
    from fees f full outer join billed b on b.vendor = f.partner_name
)
{{ recon_output(match=false) }}

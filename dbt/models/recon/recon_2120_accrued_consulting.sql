-- 2120 Accrued Consulting: approved timesheets for the month not yet billed.
with src_k as (
    select '2120' as account, t.consultant_firm as key, t.consultant_firm as party, date '{{ close_date() }}' as item_date,
           t.sow as reference, cast(t.hours as varchar) || ' hours x ' || cast(t.rate as varchar) || ' - ' || t.service_month as description,
           'Timesheets ' || cast(t.amount as varchar) || ', billed ' || cast(coalesce(b.billed, 0) as varchar) as detail,
           -greatest(0, t.amount - coalesce(b.billed, 0)) as amount
    from {{ source('raw_vendor_portals', 'consulting_timesheets') }} t
    left join (select vendor, service_period, sum(amount) as billed from {{ source('netsuite_reports', 'ap_bills') }}
                where gl_posting_date <= date '{{ close_date() }}' and gl_account in ('6200') group by 1, 2) b on b.vendor = t.consultant_firm and b.service_period = t.service_month
    where t.service_month = '{{ close_period() }}'
),
gl_k as (select account, coalesce(party, '(no party)') as key, amount from ({{ recon_gl(['2120']) }}))
{{ recon_output() }}

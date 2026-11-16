-- 2130 Accrued Compute / Cloud: vendor usage dashboards at month end (GCP: usage above the commitment) less bills posted for the month.
with src_k as (
    select '2130' as account, u.vendor as key, u.vendor as party, date '{{ close_date() }}' as item_date,
           'USAGE-' || u.usage_month as reference, 'Usage ' || u.usage_month || ' per ' || u.source as description,
           'Usage ' || cast(round(u.usage_cost, 2) as varchar) || ', billed ' || cast(coalesce(b.billed, 0) as varchar) as detail,
           -greatest(0, u.usage_cost - coalesce(b.billed, 0)) as amount
    from (
        select vendor, usage_month, any_value(source) as source,
               sum(usage_cost) as usage_cost
        from {{ source('raw_vendor_portals', 'compute_usage') }}
        where usage_month = '{{ close_period() }}' and vendor <> 'Google Cloud'
        group by 1, 2
        union all
        select 'Google Cloud', usage_month, 'GCP commitment statement (overage billed)', overage_billed
        from {{ source('raw_vendor_portals', 'gcp_commitment_statement') }} where usage_month = '{{ close_period() }}'
    ) u
    left join (select vendor, service_period, sum(amount) as billed from {{ source('netsuite_reports', 'ap_bills') }}
                where gl_posting_date <= date '{{ close_date() }}' and gl_account in ('5000','5005','5007','5010','5020','5030','5040') group by 1, 2) b on b.vendor = u.vendor and b.service_period = u.usage_month
),
gl_k as (select account, coalesce(party, '(no party)') as key, amount from ({{ recon_gl(['2130']) }}))
{{ recon_output() }}

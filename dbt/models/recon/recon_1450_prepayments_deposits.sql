-- 1450 Prepayments & Vendor Deposits: vendor-reported balances (usage drawdown, not straight-line) and deposits.
with src_k as (
    select '1450' as account, 'Google Cloud' as key, 'Google Cloud' as party, date '{{ close_date() }}' as item_date, 'GCP-COMMIT-2026' as reference,
           'Committed-use prepayment remaining per GCP statement' as description, 'Usage ' || usage_month as detail,
           remaining_commitment as amount
    from {{ source('raw_vendor_portals', 'gcp_commitment_statement') }} where usage_month = '{{ close_period() }}'
    union all
    select '1450', vendor, vendor, date '{{ close_date() }}', 'SKYDIAL-' || statement_month, 'Prepaid telephony credits per vendor statement',
           'Statement ' || statement_month, ending_balance
    from {{ source('raw_vendor_portals', 'vendor_statements_skydial') }} where statement_month = '{{ close_period() }}'
    union all
    select '1450', vendor, vendor, date '{{ close_date() }}', upper(vendor) || '-' || usage_month, 'Usage commitment remaining per vendor drawdown report',
           'Usage ' || usage_month, ending_commit
    from {{ source('raw_vendor_portals', 'vendor_drawdown_reports') }} where usage_month = '{{ close_period() }}'
    union all
    select '1450', vendor, vendor, paid_date, reference, type || ' - ' || terms, 'Deposit', amount
    from {{ source('netsuite_reports', 'vendor_deposits') }}
    where paid_date <= date '{{ close_date() }}' and type <> 'Committed-use prepayment'
),
gl_k as (select account, coalesce(party, '(no party)') as key, amount from ({{ recon_gl(['1450']) }}))
{{ recon_output() }}

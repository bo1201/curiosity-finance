-- 2010 Ramp Card Payable: Ramp statement balance for the close month (autopays after the close).
with src_k as (
    select '2010' as account, 'Ramp' as key, 'Ramp' as party, date '{{ close_date() }}' as item_date, 'RAMP-STMT-' || statement_month as reference,
           'Ramp statement balance (autopay ' || cast(autopay_date as varchar) || ')' as description, null as detail,
           -statement_balance as amount
    from {{ source('raw_ramp', 'ramp_statements') }} where statement_month = '{{ close_period() }}'
),
extra_k as (
    select '2010' as account, 'Ramp transaction not synced to NetSuite' as item_type, merchant as key,
           'RAMP-' || cast(txn_date as varchar) as reference,
           sync_status || ' - ' || merchant || ' ' || cast(txn_date as varchar) || ' (GL ' || gl_account || ')' as description,
           amount as amount
    from {{ source('raw_ramp', 'ramp_transactions') }}
    where txn_date <= date '{{ close_date() }}' and sync_status <> 'Synced'
)
{{ recon_output(match=false, extra=true) }}

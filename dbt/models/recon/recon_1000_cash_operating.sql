-- 1000 Cash - Operating: bank statement balance, reconciling items from the worked example (recon_1000_cash).
with src_k as (
    select '1000' as account, 'First Harbor Bank' as key, 'First Harbor Bank' as party, date '{{ close_date() }}' as item_date,
           'Statement ' || statement_month as reference, 'Bank statement ending balance' as description,
           null as detail, ending_balance as amount
    from {{ source('raw_bank', 'bank_statement_month_end_balances') }}
    where statement_month = '{{ close_period() }}'
),
extra_k as (
    select '1000' as account, item_type, coalesce(reference, item_type) as key, reference,
           item_type || coalesce(' - GL ' || cast(gl_amount as varchar), '') || coalesce(' / bank ' || cast(bank_amount as varchar), '') as description,
           difference as amount
    from {{ ref('recon_1000_cash') }}
    where section = '2 ITEM'
)
{{ recon_output(match=false, extra=true) }}

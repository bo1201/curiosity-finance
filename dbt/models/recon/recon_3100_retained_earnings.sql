-- 3100 Retained Earnings: FY2024 closing retained earnings (opening balance entry) plus prior fiscal years' net income.
-- The GL balance comes from the trial balance, which rolls prior-year P&L into retained earnings on 1 January.
with src_k as (
    select '3100' as account, 'Opening' as key, 'Opening balance entry' as party, je_date as item_date, je_id as reference,
           'Retained earnings at 12/31/2024' as description, null as detail, sum(amount) as amount
    from ({{ recon_gl(['3100']) }}) where je_id = 'JE-OB-20241231'
    group by je_date, je_id
    union all
    select '3100', 'FY' || substr(period, 1, 4), 'Prior-year P&L', cast(substr(period, 1, 4) || '-12-31' as date), 'TB-' || period,
           'FY' || substr(period, 1, 4) || ' net income (loss) closed to retained earnings', null, sum(ending_balance)
    from {{ source('netsuite_reports', 'trial_balance_monthly') }}
    where statement = 'PL' and substr(period, 6, 2) = '12' and period < '{{ close_period() }}' and period >= '2025-01'
    group by period
)
{{ recon_output(match=false) }}

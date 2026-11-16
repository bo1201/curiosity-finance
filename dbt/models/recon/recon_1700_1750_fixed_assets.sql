-- 1700 / 1710 Fixed Assets and 1750 Accumulated Depreciation: fixed asset register at the close.
-- Straight-line, full month in the month placed in service, capped at useful life; disposed assets drop off.
with fa as (
    select *,
           least(useful_life_months, greatest(0, date_diff('month', date_trunc('month', in_service_date), date_trunc('month', date '{{ close_date() }}')) + 1)) as months_depreciated
    from {{ source('netsuite_reports', 'fixed_asset_register') }}
    where in_service_date <= date '{{ close_date() }}' and (disposal_date is null or disposal_date > date '{{ close_date() }}')
),
src_k as (
    select gl_account as account, asset_id as key, vendor as party, in_service_date as item_date, asset_id as reference,
           description || ' (' || asset_class || ')' as description, 'Life ' || cast(useful_life_months as varchar) || ' months' as detail,
           cost as amount
    from fa
    union all
    select '1750', asset_id, vendor, in_service_date, asset_id,
           'Accumulated depreciation - ' || description,
           cast(months_depreciated as varchar) || ' of ' || cast(useful_life_months as varchar) || ' months x ' || cast(monthly_depreciation as varchar),
           -monthly_depreciation * months_depreciated
    from fa
),
disposed as (
    select *, least(useful_life_months, greatest(0, date_diff('month', date_trunc('month', in_service_date), date_trunc('month', date '{{ close_date() }}')) + 1)) as months_to_close
    from {{ source('netsuite_reports', 'fixed_asset_register') }}
    where disposal_date <= date '{{ close_date() }}' and disposal_date >= date '{{ fy_start() }}'
),
loss_booked as (select count(*) as n from {{ ref('gl_detail') }} where account = '6850' and je_date <= date '{{ close_date() }}' and je_date >= date '{{ fy_start() }}'),
extra_k as (
    -- disposed this year per the register, no disposal entry in GL (6850 empty): asset still on the books and depreciating
    select gl_account as account, 'Disposal not booked in GL' as item_type, asset_id as key, asset_id as reference,
           description || ' disposed ' || cast(disposal_date as varchar) || ' - remove cost' as description, cost as amount
    from disposed where (select n from loss_booked) = 0
    union all
    select '1750', 'Disposal not booked in GL', asset_id, asset_id,
           description || ' - remove accumulated depreciation (GL kept depreciating after disposal)', -monthly_depreciation * months_to_close
    from disposed where (select n from loss_booked) = 0
),
note_k as (
    select gl_account as account, 'Below $2,500 capitalization threshold - expense' as item_type, asset_id as key, asset_id as reference,
           description as description, cost as amount
    from fa where cost > 0 and cost < 2500
    union all
    select gl_account, 'Negative cost in register (credit / rebate set up as an asset)', asset_id, asset_id, description, cost
    from fa where cost < 0
    union all
    select gl_account, 'Ramp refund not synced to NetSuite - asset may still be depreciating', merchant, 'RAMP-' || cast(txn_date as varchar),
           merchant || ' refund ' || cast(txn_date as varchar), amount
    from {{ source('raw_ramp', 'ramp_transactions') }}
    where txn_date <= date '{{ close_date() }}' and sync_status <> 'Synced' and gl_account in ('1700', '1710')
)
{{ recon_output(match=false, extra=true, notes=true) }}

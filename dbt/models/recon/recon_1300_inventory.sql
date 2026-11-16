-- 1300 Inventory - Hardware: physical count at the close (support), perpetual records, and GL.
with cnt as (select * from {{ source('close_support', 'inventory_count_2026_10_31') }}),
src_k as (
    select '1300' as account, sku as key, 'Warehouse - Oakland 3PL' as party, count_date as item_date, sku as reference,
           description || ' - ' || cast(physical_count_qty as varchar) || ' counted x ' || cast(unit_cost as varchar) as description,
           'Perpetual qty ' || cast(perpetual_qty as varchar) as detail,
           physical_count_qty * unit_cost as amount
    from cnt
),
mv as (select * from {{ source('netsuite_reports', 'inventory_movements') }} where date <= date '{{ close_date() }}'),
gl as ({{ recon_gl(['1300']) }}),
ship_gl as (select reference, sum(amount) as amount from gl where reference like 'SHP-%' group by 1),
-- the GL export starts 1/1/2025, so compare shipments from then on
ship_mv as (select reference, sum(extended_cost) as amount from mv where movement_type = 'SHIPMENT' and date >= date '2025-01-01' group by 1),
extra_k as (
    select '1300' as account, 'Count variance (perpetual vs physical)' as item_type, sku as key, sku as reference,
           cast(perpetual_qty - physical_count_qty as varchar) || ' units x ' || cast(unit_cost as varchar) as description,
           (perpetual_qty - physical_count_qty) * unit_cost as amount
    from cnt
    union all
    select '1300',
           case when g.reference is null then 'Shipment not relieved in GL' when m.reference is null then 'GL relief with no shipment' else 'Relief amount differs' end,
           coalesce(g.reference, m.reference), coalesce(g.reference, m.reference), 'COGS relief GL vs perpetual',
           coalesce(g.amount, 0) - coalesce(m.amount, 0)
    from ship_gl g full outer join ship_mv m on g.reference = m.reference
    where abs(coalesce(g.amount, 0) - coalesce(m.amount, 0)) > 0.005
    union all
    -- whatever is left is receipts / opening balance: GL (bills + 12/31/2024 opening) vs perpetual receipts and pre-2025 activity
    select '1300', 'Receipts / opening: GL vs perpetual records - investigate', 'RECEIPTS', 'BILL / OB',
           'GL non-shipment activity vs perpetual records excluding 2025+ shipments',
           (select coalesce(sum(amount), 0) from gl where coalesce(reference, '') not like 'SHP-%')
           - (select coalesce(sum(extended_cost), 0) from mv where not (movement_type = 'SHIPMENT' and date >= date '2025-01-01'))
)
{{ recon_output(match=false, extra=true) }}

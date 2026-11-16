-- 1850 ROU Asset, 2400 Lease Liability - Current, 2700 Lease Liability - Noncurrent: ASC 842 schedule at the close.
with s as (select * from {{ source('close_support', 'lease_schedule') }} where month = '{{ close_period() }}'),
src_k as (
    select '1850' as account, lease_id as key, 'Mission Bay Office Leasing' as party, date '{{ close_date() }}' as item_date, lease_id as reference,
           'ROU asset per lease schedule' as description, month as detail, rou_asset_end as amount from s
    union all
    select '2400', lease_id, 'Mission Bay Office Leasing', date '{{ close_date() }}', lease_id, 'Lease liability due within 12 months', month, -current_liability_end from s
    union all
    select '2700', lease_id, 'Mission Bay Office Leasing', date '{{ close_date() }}', lease_id, 'Lease liability due after 12 months', month, -noncurrent_liability_end from s
),
gl as (select account, sum(amount) as amount from ({{ recon_gl(['2400', '2700']) }}) group by 1),
tot as (
    select (select sum(amount) from gl) as gl_total,
           (select sum(amount) from src_k where account in ('2400', '2700')) as src_total,
           (select amount from gl where account = '2400') as gl_current,
           (select sum(amount) from src_k where account = '2400') as src_current
),
extra_k as (
    -- total liability agrees, split doesn't: current / noncurrent reclass not updated
    select '2400' as account, 'Current / noncurrent split not updated' as item_type, 'LEASE-001' as key, 'LEASE-001' as reference,
           'Reclass to current portion per schedule' as description, gl_current - src_current as amount
    from tot where abs(gl_total - src_total) <= 1
    union all
    select '2700', 'Current / noncurrent split not updated', 'LEASE-001', 'LEASE-001', 'Reclass to current portion per schedule', -(gl_current - src_current)
    from tot where abs(gl_total - src_total) <= 1
)
{{ recon_output(match=false, extra=true) }}

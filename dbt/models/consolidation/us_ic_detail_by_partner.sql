-- US parent: intercompany detail by trading partner, exported from NetSuite (GL lines on the intercompany accounts,
-- party = the affiliate). Balance sheet accounts cumulative to the close; P&L accounts year to date.
with ent as (select * from {{ source('entities', 'entities') }})
select e.entity_id as trading_partner, j.party as trading_partner_name, j.account, j.account_name, j.je_id, j.je_date,
       j.reference, j.memo as description, j.debit - j.credit as amount, c.statement
from {{ source('netsuite_reports', 'journal_entries') }} j
join ent e on e.entity_name = j.party
join {{ source('netsuite_reports', 'chart_of_accounts') }} c using (account)
where j.account in ('1900', '1910', '1950', '2900', '4110', '4500', '4510', '6250')
  and j.je_date <= date '{{ close_date() }}'
  and (c.statement = 'BS' or j.je_date >= date '{{ fy_start() }}')

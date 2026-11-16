-- Balance sheet balances by account and party (customer / vendor / employee) at the close date.
-- Start here for any GL-vs-subledger reconciliation.
select account, account_name, coalesce(party, '') as party, round(sum(amount), 2) as balance
from {{ ref('gl_detail') }}
where je_date <= date '{{ close_date() }}' and account < '3000'
group by 1, 2, 3
having abs(sum(amount)) > 0.005

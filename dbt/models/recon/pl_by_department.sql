-- P&L by department: close-month and fiscal-YTD GL activity per P&L account and department (debit +, credit -).
-- Revenue, other income and income tax carry no department. A department id missing from the department list is kept
-- (and named as such) so it surfaces instead of disappearing.
select
    g.account, g.account_name, c.account_type,
    coalesce(g.department_id, '') as department_id,
    coalesce(g.department, d.department_name,
             case when g.department_id is null then 'No department' else 'Dept ' || g.department_id || ' (not in department list)' end) as department,
    coalesce(g.department_category, d.department_category, case when g.department_id is null then '' else 'Unmapped' end) as department_category,
    round(sum(case when g.period = '{{ close_period() }}' then g.amount else 0 end), 2) as current_month,
    round(sum(g.amount), 2) as ytd
from {{ ref('gl_detail') }} g
join {{ source('netsuite_reports', 'chart_of_accounts') }} c on c.account = g.account
left join {{ source('netsuite_reports', 'departments') }} d on d.department_id = g.department_id
where c.statement = 'PL' and g.period between '{{ fy_start_period() }}' and '{{ close_period() }}'
group by 1, 2, 3, 4, 5, 6

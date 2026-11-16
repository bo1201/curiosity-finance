# Answer key (spoilers)

Try your own reconciliations first.

- `answer_key.csv` — every planted item: account, period, type, description, amount, where to find it, and
  whether it is an error or a legitimate item to explain.
- `solution_checks.py` — reference GL-vs-subledger reconciliations for every balance sheet account at 10/31/2026 (Oct-2026 close).
  Run `python answer_key/solution_checks.py`.
- `control_check_mapping.csv` — which control check in `sql/09_control_checks.sql` surfaces which planted item.

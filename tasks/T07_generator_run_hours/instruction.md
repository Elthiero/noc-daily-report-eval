Write the **generator usage** section of the daily report.

For every `GRID_GEN` site, compute the generator run hours of the report day
with rule R1. Sites with no run time get 0.

Return exactly these columns:

| column | type | notes |
|---|---|---|
| site_id | VARCHAR | every `GRID_GEN` site |
| run_hours | DOUBLE | rounded to 2 decimals |

One row per `GRID_GEN` site. Row order does not matter.

Write the **generator usage** section of the daily report: the generator run
hours of the report day for every `GRID_GEN` site (0 if the generator did not
run).

Return exactly these columns:

| column | type | notes |
|---|---|---|
| site_id | VARCHAR | every `GRID_GEN` site |
| run_hours | DOUBLE | rounded to 2 decimals |

One row per `GRID_GEN` site. Row order does not matter.

Write the **site summary** of the daily report: one row per site, which the
NOC shift lead reads first every morning. For every site in `sites`, for the
report day:

- `outage_minutes`: the site's outage minutes (0 if none).
- `network_availability_pct`: the network availability over all cells of the
  site.
- `tickets`: the number of trouble tickets of the site opened on the report
  day (0 if none).
- `data_gb`: the data volume of all cells of the site in GB (0 if none).
- `generator_run_hours`: the generator run hours for `GRID_GEN` sites (0 if
  the generator did not run); NULL for all other sites, which have no
  generator.
- `worst_root_cause`: the root cause of the site's outage with the most
  outage minutes in the report day (ties: the earliest start); `NONE` if the
  site had no outage overlapping the report day.
- `status`: `RED` if outage minutes are 60 or more or network availability is
  below 99 %; otherwise `AMBER` if the site had any outage minutes or any
  ticket; otherwise `GREEN`. Compare the unrounded values.

Return exactly these columns:

| column | type | notes |
|---|---|---|
| site_id | VARCHAR | every site, 60 rows |
| outage_minutes | DOUBLE | rounded to 2 decimals |
| network_availability_pct | DOUBLE | percent, rounded to 3 decimals |
| tickets | INTEGER | |
| data_gb | DOUBLE | rounded to 3 decimals |
| generator_run_hours | DOUBLE | rounded to 2 decimals, NULL for non-generator sites |
| worst_root_cause | VARCHAR | `POWER`, `TRANSMISSION`, `EQUIPMENT` or `NONE` |
| status | VARCHAR | `RED`, `AMBER` or `GREEN` |

Row order does not matter.

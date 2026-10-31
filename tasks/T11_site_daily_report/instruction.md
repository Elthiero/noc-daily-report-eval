Write the **site summary** of the daily report: one row per site, which the
NOC shift lead reads first every morning.

For every site in `sites`, compute for the report day:

- `outage_minutes`: outage minutes of the site (L1 to L4), 0 if none.
- `network_availability_pct`: network availability (N1) over all cells of the site.
- `tickets`: number of trouble tickets of the site (W1 to W3), 0 if none.
- `data_gb`: data volume of all cells of the site in GB (P1 to P5, K5), 0 if none.
- `generator_run_hours`: generator run hours (R1) for `GRID_GEN` sites (0 if
  no run time); NULL for all other sites, which have no generator.
- `worst_root_cause`: the root cause (L5) of the site's outage with the most
  outage minutes in the report day (ties: the earliest start); `NONE` if the
  site had no outage.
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

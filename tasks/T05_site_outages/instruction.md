Write the **site outages** section of the daily report: for every site with at
least one outage overlapping the report day, the number of its outages that
overlap the report day and its outage minutes of the report day.

Return exactly these columns:

| column | type | notes |
|---|---|---|
| site_id | VARCHAR | |
| outage_count | INTEGER | outages overlapping the report day |
| outage_minutes | DOUBLE | rounded to 2 decimals |

One row per site. Row order does not matter.

Write the **site outages** section of the daily report.

Using the alarm rules L1 to L4, build the site outages and report, for every
site with at least one outage overlapping the report day, how many outages
overlap the report day and how many outage minutes fall inside it.

Return exactly these columns:

| column | type | notes |
|---|---|---|
| site_id | VARCHAR | |
| outage_count | INTEGER | outages (after merging flaps) that overlap the report day |
| outage_minutes | DOUBLE | minutes inside the report day, rounded to 2 decimals |

One row per site. Row order does not matter.

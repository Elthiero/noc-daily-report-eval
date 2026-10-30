Write the **battery backup** section of the daily report, used by the
power team to plan battery replacements.

Using the alarm rules L1 to L3 and L5 and rule B1, list every site outage
overlapping the report day that has a `MAINS FAILURE` active at its start,
with its battery backup time in minutes.

Return exactly these columns:

| column | type | notes |
|---|---|---|
| site_id | VARCHAR | |
| outage_start_utc | TIMESTAMP | start of the merged outage, in UTC |
| battery_minutes | DOUBLE | rounded to 2 decimals |

One row per outage. Row order does not matter.

Write the **battery backup** section of the daily report, used by the power
team to plan battery replacements: every site outage overlapping the report
day that has a battery backup time, with that time in minutes.

Return exactly these columns:

| column | type | notes |
|---|---|---|
| site_id | VARCHAR | |
| outage_start_utc | TIMESTAMP | start of the outage, in UTC |
| battery_minutes | DOUBLE | rounded to 2 decimals |

One row per outage. Row order does not matter.

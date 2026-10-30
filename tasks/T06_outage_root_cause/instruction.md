Write the **outage root cause** section of the daily report.

Using the alarm rules L1 to L5, list every site outage (after merging flaps)
that overlaps the report day, with its start time and its root cause.

Return exactly these columns:

| column | type | notes |
|---|---|---|
| site_id | VARCHAR | |
| outage_start_utc | TIMESTAMP | start of the merged outage, in UTC |
| root_cause | VARCHAR | `POWER`, `TRANSMISSION` or `EQUIPMENT` |

One row per outage. Row order does not matter.

Write the **outage root cause** section of the daily report: every site outage
overlapping the report day, with its start and its root cause.

Return exactly these columns:

| column | type | notes |
|---|---|---|
| site_id | VARCHAR | |
| outage_start_utc | TIMESTAMP | start of the outage, in UTC |
| root_cause | VARCHAR | `POWER`, `TRANSMISSION` or `EQUIPMENT` |

One row per outage. Row order does not matter.

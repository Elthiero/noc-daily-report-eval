Write the **trouble tickets** section of the daily report.

Using the alarm rules L1 to L3 and the correlation rules W1 to W3, list every
trouble ticket of the report day: one row per alarm instance that opens a
ticket.

Return exactly these columns:

| column | type | notes |
|---|---|---|
| site_id | VARCHAR | |
| alarm_name | VARCHAR | the alarm that opens the ticket |
| raised_at_utc | TIMESTAMP | start of that alarm instance (for `SITE DOWN`, of the merged outage), in UTC |

One row per ticket. Row order does not matter.

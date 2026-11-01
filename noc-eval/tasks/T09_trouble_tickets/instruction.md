Write the **trouble tickets** section of the daily report: every trouble
ticket opened on the report day.

Return exactly these columns:

| column | type | notes |
|---|---|---|
| site_id | VARCHAR | |
| alarm_name | VARCHAR | the alarm that opens the ticket |
| raised_at_utc | TIMESTAMP | when the ticket was opened, in UTC |

One row per ticket. Row order does not matter.

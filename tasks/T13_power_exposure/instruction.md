Write the **power exposure** section of the daily report, used by the power
team to decide where to add batteries or generators.

Using the alarm rules L1 and L2 and the power exposure rules E1 to E3, report
for every site with power alarm minutes on the report day its power alarm
minutes and its unprotected minutes.

Return exactly these columns:

| column | type | notes |
|---|---|---|
| site_id | VARCHAR | every site with more than 0 power alarm minutes |
| power_alarm_minutes | DOUBLE | rule E1, rounded to 2 decimals |
| unprotected_minutes | DOUBLE | rule E2, rounded to 2 decimals |

One row per site. Row order does not matter.

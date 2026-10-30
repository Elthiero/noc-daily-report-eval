Write the **counter availability** section of the daily report (the
availability seen in the counter files, before alarms are taken into account).

For every cell that has at least one counter period on the report day, report
how many distinct 15 minute periods were collected for it on that day and its
counter availability (K3). Follow the counter rules P1 to P5.

Return exactly these columns:

| column | type | notes |
|---|---|---|
| cell_id | VARCHAR | |
| collected_rops | INTEGER | number of distinct periods with data on the report day |
| availability_pct | DOUBLE | percent, rounded to 2 decimals |

One row per cell. Row order does not matter.

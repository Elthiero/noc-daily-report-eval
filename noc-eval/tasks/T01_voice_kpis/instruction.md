Write the **voice KPI** section of the daily report: the call setup success
rate and the call drop rate of the report day for every district and
technology, for 2G and 3G cells (4G has no voice counters in this export).

Return exactly these columns:

| column | type | notes |
|---|---|---|
| district | VARCHAR | |
| technology | VARCHAR | `2G` or `3G` |
| cssr_pct | DOUBLE | percent, rounded to 2 decimals |
| cdr_pct | DOUBLE | percent, rounded to 2 decimals |

One row per district and technology that has counter files on the report day.
Row order does not matter.

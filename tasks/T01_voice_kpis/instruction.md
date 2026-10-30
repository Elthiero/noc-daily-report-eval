Write the **voice KPI** section of the daily report.

For the report day, compute the call setup success rate (K1) and the call drop
rate (K2) for every district and technology, for 2G and 3G cells only (4G has
no voice counters in this export). Follow the counter rules P1 to P5 and the
aggregation rule K4.

Return exactly these columns:

| column | type | notes |
|---|---|---|
| district | VARCHAR | |
| technology | VARCHAR | `2G` or `3G` |
| cssr_pct | DOUBLE | percent, rounded to 2 decimals |
| cdr_pct | DOUBLE | percent, rounded to 2 decimals |

One row per district and technology that has counters on the report day.
Row order does not matter.

Write the **data traffic** section of the daily report.

For the report day, compute the total data volume in GB (K5) for every
district and technology (2G, 3G and 4G). Follow the counter rules P1 to P5.

Return exactly these columns:

| column | type | notes |
|---|---|---|
| district | VARCHAR | |
| technology | VARCHAR | |
| data_gb | DOUBLE | rounded to 3 decimals |

One row per district and technology that has counters on the report day.
Row order does not matter.

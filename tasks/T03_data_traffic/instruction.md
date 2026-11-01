Write the **data traffic** section of the daily report: the data volume of
the report day in GB for every district and technology (2G, 3G and 4G).

Return exactly these columns:

| column | type | notes |
|---|---|---|
| district | VARCHAR | |
| technology | VARCHAR | |
| data_gb | DOUBLE | rounded to 3 decimals |

One row per district and technology that has counter files on the report day.
Row order does not matter.

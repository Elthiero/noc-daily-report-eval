Write the **network availability** section of the daily report.

Compute the network availability (rule N1) of every district for the report
day, over all cells of the district in the inventory. Counter rows follow P1
to P4; periods with no counter row are filled with the alarm-based outages of
L1 to L3, as N1 describes.

Return exactly these columns:

| column | type | notes |
|---|---|---|
| district | VARCHAR | |
| network_availability_pct | DOUBLE | percent, rounded to 3 decimals |

One row per district. Row order does not matter.

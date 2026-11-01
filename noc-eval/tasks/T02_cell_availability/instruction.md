Write the **counter availability** section of the daily report: for every cell
with at least one counter file on the report day, the number of periods of
the report day it has a file for, and its counter availability.

Return exactly these columns:

| column | type | notes |
|---|---|---|
| cell_id | VARCHAR | |
| collected_rops | INTEGER | number of distinct periods of the report day with a file |
| availability_pct | DOUBLE | percent, rounded to 2 decimals |

One row per cell. Row order does not matter.

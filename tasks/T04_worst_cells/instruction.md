Write the **worst cells** section of the daily report.

Among 2G and 3G cells with **at least 500 successful call setups** on the
report day, list the 10 cells with the highest call drop rate (K2) on the
report day. Rank by the exact (unrounded) drop rate, highest first; break
ties by `cell_id` ascending. Follow the counter rules P1 to P5.

Return exactly these columns:

| column | type | notes |
|---|---|---|
| report_rank | INTEGER | 1 to 10 |
| cell_id | VARCHAR | |
| call_setup_success | INTEGER | total successful setups on the report day |
| drop_rate_pct | DOUBLE | percent, rounded to 2 decimals |

Exactly 10 rows. Row order does not matter (the rank column carries the
order).

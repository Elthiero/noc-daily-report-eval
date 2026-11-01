-- Mistake: Ranks by the average of 15 minute drop rates (violates K1/K2).
WITH pm AS (
    SELECT p.*, c.site_id, c.technology, s.district,
           CASE WHEN k.clock_mode = 'LOCAL' THEN p.ne_period_start - INTERVAL 2 HOUR
                ELSE p.ne_period_start END AS period_utc
    FROM pm_cell_15min p
    JOIN cells c ON c.cell_id = p.cell_id
    JOIN sites s ON s.site_id = c.site_id
    JOIN ne_clock_config k
      ON k.site_id = c.site_id
     AND p.collected_at_utc >= k.valid_from_utc
     AND (k.valid_to_utc IS NULL OR p.collected_at_utc < k.valid_to_utc)
),
latest AS (
    SELECT * FROM pm
    QUALIFY ROW_NUMBER() OVER (PARTITION BY cell_id, period_utc ORDER BY collected_at_utc DESC) = 1
),
day AS (
    SELECT * FROM latest
    WHERE period_utc >= TIMESTAMP '2026-10-26 22:00:00'
      AND period_utc <  TIMESTAMP '2026-10-27 22:00:00'
),
agg AS (
    SELECT cell_id, SUM(call_setup_success) AS succ,
           AVG(100.0 * call_drops / NULLIF(call_setup_success, 0)) AS rate
    FROM day WHERE technology IN ('2G', '3G')
    GROUP BY cell_id HAVING SUM(call_setup_success) >= 500
)
SELECT ROW_NUMBER() OVER (ORDER BY rate DESC, cell_id) AS report_rank, cell_id,
       succ AS call_setup_success, ROUND(rate, 2) AS drop_rate_pct
FROM agg QUALIFY report_rank <= 10

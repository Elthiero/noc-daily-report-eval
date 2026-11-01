-- Mistake: Averages per-cell percentages instead of summing counters first (violates K1/K2).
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
per_cell AS (
    SELECT district, technology, cell_id,
           100.0 * SUM(call_setup_success) / NULLIF(SUM(call_attempts), 0) AS cssr,
           100.0 * SUM(call_drops) / NULLIF(SUM(call_setup_success), 0) AS cdr
    FROM day WHERE technology IN ('2G', '3G') GROUP BY 1, 2, 3
)
SELECT district, technology, ROUND(AVG(cssr), 2) AS cssr_pct, ROUND(AVG(cdr), 2) AS cdr_pct
FROM per_cell GROUP BY 1, 2

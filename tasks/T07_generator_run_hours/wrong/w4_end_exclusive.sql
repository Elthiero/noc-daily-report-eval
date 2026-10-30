-- Mistake: Excludes the reading at the end of the day, losing the last hour (violates R1 'including both ends').
WITH r AS (
    SELECT DISTINCT site_id, reading_ts_utc, run_hours_meter
    FROM genset_readings
    WHERE reading_ts_utc >= TIMESTAMP '2026-10-26 22:00:00'
      AND reading_ts_utc < TIMESTAMP '2026-10-27 22:00:00'
),
steps AS (
    SELECT site_id, run_hours_meter AS v,
           LAG(run_hours_meter) OVER (PARTITION BY site_id ORDER BY reading_ts_utc) AS pv
    FROM r
)
SELECT s.site_id,
       ROUND(COALESCE(SUM(CASE WHEN steps.pv IS NULL THEN 0
                               WHEN steps.v < steps.pv THEN steps.v
                               ELSE steps.v - steps.pv END), 0), 2) AS run_hours
FROM sites s
LEFT JOIN steps ON steps.site_id = s.site_id
WHERE s.power_type = 'GRID_GEN'
GROUP BY s.site_id

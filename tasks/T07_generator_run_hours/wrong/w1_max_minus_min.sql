-- Mistake: Uses the highest minus the lowest reading of the day, which breaks when a meter was reset (violates R1).
SELECT s.site_id, ROUND(COALESCE(MAX(g.run_hours_meter) - MIN(g.run_hours_meter), 0), 2) AS run_hours
FROM sites s LEFT JOIN genset_readings g ON g.site_id = s.site_id
  AND g.reading_ts_utc BETWEEN TIMESTAMP '2026-10-26 22:00:00' AND TIMESTAMP '2026-10-27 22:00:00'
WHERE s.power_type = 'GRID_GEN' GROUP BY s.site_id

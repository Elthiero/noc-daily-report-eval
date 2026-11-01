-- Mistake: Pairs every RAISE message with the next CLEAR, so re-sent raises create extra overlapping outages (violates L2).
WITH raises AS (
    SELECT r.site_id, r.event_ts_utc AS o_start,
           (SELECT MIN(c.event_ts_utc) FROM alarm_events c
            WHERE c.site_id = r.site_id AND c.alarm_name = 'SITE DOWN' AND c.event_type = 'CLEAR'
              AND c.event_ts_utc > r.event_ts_utc) AS o_end
    FROM alarm_events r WHERE r.alarm_name = 'SITE DOWN' AND r.event_type = 'RAISE'
),
in_day AS (
    SELECT * FROM raises
    WHERE o_start < TIMESTAMP '2026-10-27 22:00:00'
      AND (o_end IS NULL OR o_end > TIMESTAMP '2026-10-26 22:00:00')
)
SELECT site_id, COUNT(*) AS outage_count,
       ROUND(SUM(epoch(LEAST(COALESCE(o_end, TIMESTAMP '2026-10-27 22:00:00'), TIMESTAMP '2026-10-27 22:00:00')
                       - GREATEST(o_start, TIMESTAMP '2026-10-26 22:00:00'))) / 60.0, 2) AS outage_minutes
FROM in_day GROUP BY site_id

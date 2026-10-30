-- Mistake: Opens a ticket for every RAISE message, so duplicate re-sends and each flap of a site create extra tickets (violates L2/W1).
WITH ev AS (
    SELECT site_id, alarm_name, event_type, event_ts_utc,
           LAG(event_type) OVER (PARTITION BY site_id, alarm_name ORDER BY event_ts_utc) AS prev_type
    FROM alarm_events
),
effective AS (
    -- L2: keep only messages that change the alarm state (drops duplicate
    -- raises and orphan clears)
    SELECT * FROM ev
    WHERE (prev_type IS NULL AND event_type = 'RAISE')
       OR (prev_type IS NOT NULL AND event_type <> prev_type)
),
inst AS (
    SELECT site_id, alarm_name, start_ts, end_ts FROM (
        SELECT site_id, alarm_name, event_type, event_ts_utc AS start_ts,
               LEAD(event_ts_utc) OVER (PARTITION BY site_id, alarm_name ORDER BY event_ts_utc) AS end_ts
        FROM effective
    ) WHERE event_type = 'RAISE'
),
sd AS (
    SELECT site_id, start_ts, end_ts,
           LAG(end_ts) OVER (PARTITION BY site_id ORDER BY start_ts) AS prev_end
    FROM inst WHERE alarm_name = 'SITE DOWN'
),
grp AS (
    SELECT *, SUM(CASE WHEN prev_end IS NOT NULL AND start_ts - prev_end < INTERVAL 5 MINUTE
                       THEN 0 ELSE 1 END) OVER (PARTITION BY site_id ORDER BY start_ts) AS gid
    FROM sd
),
outage AS (
    SELECT site_id, gid, MIN(start_ts) AS o_start,
           CASE WHEN COUNT(end_ts) < COUNT(*) THEN NULL ELSE MAX(end_ts) END AS o_end
    FROM grp GROUP BY site_id, gid
),
in_day AS (
    SELECT * FROM outage
    WHERE o_start < TIMESTAMP '2026-10-27 22:00:00'
      AND (o_end IS NULL OR o_end > TIMESTAMP '2026-10-26 22:00:00')
),
all_inst AS (
    SELECT site_id, alarm_name, start_ts, end_ts FROM inst WHERE alarm_name <> 'SITE DOWN'
    UNION ALL
    SELECT site_id, 'SITE DOWN', o_start, o_end FROM outage
)
SELECT c.site_id, c.alarm_name, c.event_ts_utc AS raised_at_utc
FROM (SELECT site_id, alarm_name, event_ts_utc AS start_ts, event_ts_utc FROM alarm_events
      WHERE event_type = 'RAISE') c
WHERE c.alarm_name <> 'GENERATOR RUNNING'
  AND c.start_ts >= TIMESTAMP '2026-10-26 22:00:00' AND c.start_ts < TIMESTAMP '2026-10-27 22:00:00'
  AND NOT EXISTS (
      SELECT 1
      FROM alarm_correlation r
      JOIN all_inst p ON p.alarm_name = r.parent_alarm AND p.site_id = c.site_id
      WHERE r.child_alarm = c.alarm_name
        AND p.start_ts <= c.start_ts
        AND (p.end_ts IS NULL OR p.end_ts > c.start_ts))

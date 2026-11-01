-- Mistake: Adds up the durations of overlapping power alarms instead of counting each minute once (violates E1); computes E2 correctly.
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
pw AS (
    -- relevant instances clipped to the report day (E3)
    SELECT site_id, alarm_name,
           GREATEST(start_ts, TIMESTAMP '2026-10-26 22:00:00') AS s,
           LEAST(COALESCE(end_ts, TIMESTAMP '2026-10-27 22:00:00'), TIMESTAMP '2026-10-27 22:00:00') AS e
    FROM inst
    WHERE alarm_name IN ('MAINS FAILURE', 'BATTERY LOW VOLTAGE', 'RECTIFIER FAULT', 'GENERATOR RUNNING')
      AND start_ts < TIMESTAMP '2026-10-27 22:00:00'
      AND (end_ts IS NULL OR end_ts > TIMESTAMP '2026-10-26 22:00:00')
),
pts AS (
    SELECT site_id, s AS t FROM pw
    UNION
    SELECT site_id, e AS t FROM pw
),
seg AS (
    -- elementary segments between consecutive boundaries: alarm states are constant inside
    SELECT site_id, t AS a, LEAD(t) OVER (PARTITION BY site_id ORDER BY t) AS b FROM pts
),
flags AS (
    SELECT g.site_id, g.a, g.b,
           EXISTS (SELECT 1 FROM pw WHERE pw.site_id = g.site_id
                     AND pw.alarm_name IN ('MAINS FAILURE', 'BATTERY LOW VOLTAGE', 'RECTIFIER FAULT')
                     AND pw.s <= g.a AND pw.e > g.a) AS power_on,
           EXISTS (SELECT 1 FROM pw WHERE pw.site_id = g.site_id AND pw.alarm_name = 'MAINS FAILURE'
                     AND pw.s <= g.a AND pw.e > g.a) AS mains_on,
           EXISTS (SELECT 1 FROM pw WHERE pw.site_id = g.site_id AND pw.alarm_name = 'GENERATOR RUNNING'
                     AND pw.s <= g.a AND pw.e > g.a) AS gen_on
    , (SELECT SUM(epoch(pw.e - pw.s)) FROM pw WHERE pw.site_id = g.site_id
          AND pw.alarm_name IN ('MAINS FAILURE', 'BATTERY LOW VOLTAGE', 'RECTIFIER FAULT')) AS added
    FROM seg g
    WHERE g.b IS NOT NULL
)
SELECT site_id,
       ROUND(MAX(added) / 60.0, 2) AS power_alarm_minutes,
       ROUND(SUM(CASE WHEN mains_on AND NOT gen_on THEN epoch(b - a) ELSE 0 END) / 60.0, 2) AS unprotected_minutes
FROM flags
GROUP BY site_id
HAVING SUM(CASE WHEN power_on THEN epoch(b - a) ELSE 0 END) > 0

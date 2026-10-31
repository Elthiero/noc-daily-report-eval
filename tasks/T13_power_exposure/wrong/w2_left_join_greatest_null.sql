-- Mistake: Computes unprotected time as mains time minus GREATEST/LEAST overlap on a LEFT JOIN to the generator; DuckDB's GREATEST ignores NULL, so sites without a generator get 0 (violates E2), and overlapping alarms are added (violates E1).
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
clip AS (
    SELECT site_id, alarm_name,
           GREATEST(start_ts, TIMESTAMP '2026-10-26 22:00:00') AS s,
           LEAST(COALESCE(end_ts, TIMESTAMP '2026-10-27 22:00:00'), TIMESTAMP '2026-10-27 22:00:00') AS e
    FROM inst
    WHERE start_ts < TIMESTAMP '2026-10-27 22:00:00' AND (end_ts IS NULL OR end_ts > TIMESTAMP '2026-10-26 22:00:00')
),
mains AS (SELECT * FROM clip WHERE alarm_name = 'MAINS FAILURE'),
unprot AS (
    SELECT m.site_id,
           SUM(epoch(m.e - m.s)) - COALESCE(SUM(
               GREATEST(0, epoch(LEAST(m.e, g.e) - GREATEST(m.s, g.s)))), 0) AS secs
    FROM mains m
    LEFT JOIN clip g ON g.site_id = m.site_id AND g.alarm_name = 'GENERATOR RUNNING'
    GROUP BY m.site_id
),
pwr AS (
    SELECT site_id, SUM(epoch(e - s)) AS secs FROM clip
    WHERE alarm_name IN ('MAINS FAILURE', 'BATTERY LOW VOLTAGE', 'RECTIFIER FAULT')
    GROUP BY site_id
)
SELECT p.site_id, ROUND(p.secs / 60.0, 2) AS power_alarm_minutes,
       ROUND(COALESCE(u.secs, 0) / 60.0, 2) AS unprotected_minutes
FROM pwr p LEFT JOIN unprot u ON u.site_id = p.site_id
WHERE p.secs > 0

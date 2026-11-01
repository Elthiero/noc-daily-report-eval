-- Mistake: Measures from the latest MAINS FAILURE raise message before the outage, so a re-sent duplicate raise shortens the backup time (violates L2).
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
    SELECT o.site_id, o.o_start,
           (SELECT MAX(e.event_ts_utc) FROM alarm_events e
            WHERE e.site_id = o.site_id AND e.alarm_name = 'MAINS FAILURE'
              AND e.event_type = 'RAISE' AND e.event_ts_utc <= o.o_start) AS mains_start
    FROM in_day o
    JOIN inst m
      ON m.site_id = o.site_id
     AND m.alarm_name = 'MAINS FAILURE'
     AND m.start_ts <= o.o_start
     AND (m.end_ts IS NULL OR m.end_ts > o.o_start)
),
gen AS (
    SELECT pw.site_id, pw.o_start,
           SUM(CASE WHEN g.start_ts IS NULL THEN 0   -- no generator instance (GREATEST ignores NULL)
                    ELSE GREATEST(0, epoch(LEAST(COALESCE(g.end_ts, pw.o_start), pw.o_start)
                                           - GREATEST(g.start_ts, pw.mains_start))) END) AS gen_s
    FROM pw
    LEFT JOIN inst g ON g.site_id = pw.site_id AND g.alarm_name = 'GENERATOR RUNNING'
    GROUP BY pw.site_id, pw.o_start
)
SELECT pw.site_id, pw.o_start AS outage_start_utc,
       ROUND((epoch(pw.o_start - pw.mains_start) - COALESCE(gen.gen_s, 0)) / 60.0, 2) AS battery_minutes
FROM pw JOIN gen ON gen.site_id = pw.site_id AND gen.o_start = pw.o_start

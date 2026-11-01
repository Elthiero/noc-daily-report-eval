-- Mistake: Blames power for any mains failure raised in the 6 hours before the outage, even if already cleared (violates L5 'active at start').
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
)
SELECT o.site_id, o.o_start AS outage_start_utc,
       CASE
         WHEN EXISTS (SELECT 1 FROM inst i WHERE i.site_id = o.site_id
                        AND i.alarm_name IN ('MAINS FAILURE', 'BATTERY LOW VOLTAGE')
                        AND i.start_ts <= o.o_start AND i.start_ts > o.o_start - INTERVAL 6 HOUR)
           THEN 'POWER'
         WHEN EXISTS (SELECT 1 FROM inst i WHERE i.site_id = o.site_id
                        AND i.alarm_name = 'LINK DOWN'
                        AND i.start_ts <= o.o_start AND (i.end_ts IS NULL OR i.end_ts > o.o_start))
           THEN 'TRANSMISSION'
         ELSE 'EQUIPMENT'
       END AS root_cause
FROM in_day o

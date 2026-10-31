-- Mistake: Leaves out outages that have no CLEAR, so a site still down does not count (violates M1).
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
    HAVING COUNT(end_ts) = COUNT(*)
),
in_day AS (
    SELECT * FROM outage
    WHERE o_start < TIMESTAMP '2026-10-27 22:00:00'
      AND (o_end IS NULL OR o_end > TIMESTAMP '2026-10-26 22:00:00')
),
ev_o AS (
    SELECT s.district, o.site_id, o.o_start AS t, 1 AS delta
    FROM outage o JOIN sites s ON s.site_id = o.site_id
    UNION ALL
    SELECT s.district, o.site_id, o.o_end AS t, -1 AS delta
    FROM outage o JOIN sites s ON s.site_id = o.site_id
    WHERE o.o_end IS NOT NULL
),
per_ts AS (
    -- M2: all changes at the same timestamp are applied together
    SELECT district, t, SUM(delta) AS delta FROM ev_o GROUP BY district, t
),
run AS (
    SELECT district, t, SUM(delta) OVER (PARTITION BY district ORDER BY t) AS cnt FROM per_ts
),
marks AS (
    SELECT district, t, cnt,
           LAG(cnt, 1, 0) OVER (PARTITION BY district ORDER BY t) AS prev_cnt
    FROM run
),
starts AS (
    SELECT district, t AS inc_start FROM marks WHERE cnt >= 3 AND prev_cnt < 3
),
inc AS (
    SELECT st.district, st.inc_start,
           (SELECT MIN(m.t) FROM marks m
            WHERE m.district = st.district AND m.t > st.inc_start AND m.cnt < 3) AS inc_end
    FROM starts st
)
SELECT i.district,
       i.inc_start AS incident_start_utc,
       i.inc_end   AS incident_end_utc,
       (SELECT MAX(r.cnt) FROM run r
        WHERE r.district = i.district AND r.t >= i.inc_start
          AND (i.inc_end IS NULL OR r.t < i.inc_end)) AS max_concurrent_sites,
       (SELECT COUNT(DISTINCT o.site_id)
        FROM outage o JOIN sites s ON s.site_id = o.site_id
        WHERE s.district = i.district
          AND (i.inc_end IS NULL OR o.o_start < i.inc_end)
          AND (o.o_end IS NULL OR o.o_end > i.inc_start)) AS sites_affected
FROM inc i
WHERE i.inc_start >= TIMESTAMP '2026-10-26 22:00:00' AND i.inc_start < TIMESTAMP '2026-10-27 22:00:00'

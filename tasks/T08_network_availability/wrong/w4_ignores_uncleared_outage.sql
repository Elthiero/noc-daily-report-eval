-- Mistake: Fills missing periods only with outages that have a CLEAR, so a site still down at the end of the day is counted as up (violates L2/N1).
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
ev AS (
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
periods AS (
    SELECT c.cell_id, c.site_id, s.district, p.range AS ps
    FROM cells c
    JOIN sites s ON s.site_id = c.site_id
    CROSS JOIN range(TIMESTAMP '2026-10-26 22:00:00', TIMESTAMP '2026-10-27 22:00:00', INTERVAL 15 MINUTE) p
),
down_s AS (
    SELECT p.cell_id, p.ps,
           SUM(epoch(LEAST(COALESCE(o.o_end, TIMESTAMP '9999-12-31'), p.ps + INTERVAL 15 MINUTE)
                     - GREATEST(o.o_start, p.ps))) AS s
    FROM periods p
    JOIN outage o
      ON o.site_id = p.site_id
     AND o.o_start < p.ps + INTERVAL 15 MINUTE
     AND o.o_end IS NOT NULL AND o.o_end > p.ps
    GROUP BY p.cell_id, p.ps
),
avail AS (
    SELECT p.district,
           CASE WHEN d.cell_id IS NOT NULL THEN 900 - d.unavailable_seconds
                ELSE 900 - LEAST(900, COALESCE(ds.s, 0)) END AS a
    FROM periods p
    LEFT JOIN day d    ON d.cell_id = p.cell_id AND d.period_utc = p.ps
    LEFT JOIN down_s ds ON ds.cell_id = p.cell_id AND ds.ps = p.ps
)
SELECT district, ROUND(100.0 * SUM(a) / (900 * COUNT(*)), 3) AS network_availability_pct
FROM avail GROUP BY district

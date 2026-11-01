-- Mistake: Joins the raw outage rows and the raw ticket rows to each site before aggregating, so sites with several outages and tickets get multiplied minutes and tickets (classic join fan-out).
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
    SELECT c.cell_id, c.site_id, p.range AS ps
    FROM cells c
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
     AND (o.o_end IS NULL OR o.o_end > p.ps)
    GROUP BY p.cell_id, p.ps
),
av AS (
    SELECT p.site_id,
           100.0 * SUM(CASE WHEN d.cell_id IS NOT NULL THEN 900 - d.unavailable_seconds
                            ELSE 900 - LEAST(900, COALESCE(ds.s, 0)) END) / (900 * COUNT(*)) AS avail_pct
    FROM periods p
    LEFT JOIN day d     ON d.cell_id = p.cell_id AND d.period_utc = p.ps
    LEFT JOIN down_s ds ON ds.cell_id = p.cell_id AND ds.ps = p.ps
    GROUP BY p.site_id
),
om AS (
    SELECT site_id, o_start,
           epoch(LEAST(COALESCE(o_end, TIMESTAMP '2026-10-27 22:00:00'), TIMESTAMP '2026-10-27 22:00:00') - GREATEST(o_start, TIMESTAMP '2026-10-26 22:00:00')) / 60.0 AS mins
    FROM in_day
),
rc AS (
    SELECT om.*,
           CASE
             WHEN EXISTS (SELECT 1 FROM inst i WHERE i.site_id = om.site_id
                            AND i.alarm_name IN ('MAINS FAILURE', 'BATTERY LOW VOLTAGE')
                            AND i.start_ts <= om.o_start AND (i.end_ts IS NULL OR i.end_ts > om.o_start))
               THEN 'POWER'
             WHEN EXISTS (SELECT 1 FROM inst i WHERE i.site_id = om.site_id AND i.alarm_name = 'LINK DOWN'
                            AND i.start_ts <= om.o_start AND (i.end_ts IS NULL OR i.end_ts > om.o_start))
               THEN 'TRANSMISSION'
             ELSE 'EQUIPMENT'
           END AS cause
    FROM om
),
worst AS (
    SELECT site_id, cause FROM rc
    QUALIFY ROW_NUMBER() OVER (PARTITION BY site_id ORDER BY mins DESC, o_start) = 1
),
omin AS (SELECT site_id, SUM(mins) AS outage_minutes FROM om GROUP BY site_id),
all_inst AS (
    SELECT site_id, alarm_name, start_ts, end_ts FROM inst WHERE alarm_name <> 'SITE DOWN'
    UNION ALL
    SELECT site_id, 'SITE DOWN', o_start, o_end FROM outage
),
tk AS (
    SELECT c.site_id, COUNT(*) AS tickets
    FROM all_inst c
    WHERE c.alarm_name <> 'GENERATOR RUNNING'
      AND c.start_ts >= TIMESTAMP '2026-10-26 22:00:00' AND c.start_ts < TIMESTAMP '2026-10-27 22:00:00'
      AND NOT EXISTS (
      SELECT 1
      FROM alarm_correlation r
      JOIN all_inst p ON p.alarm_name = r.parent_alarm AND p.site_id = c.site_id
      WHERE r.child_alarm = c.alarm_name
        AND p.start_ts <= c.start_ts
        AND (p.end_ts IS NULL OR p.end_ts > c.start_ts))
    GROUP BY c.site_id
),
traffic AS (SELECT site_id, SUM(data_volume_mb) / 1024 AS gb FROM day GROUP BY site_id),
gr AS (
    SELECT DISTINCT site_id, reading_ts_utc, run_hours_meter
    FROM genset_readings
    WHERE reading_ts_utc >= TIMESTAMP '2026-10-26 22:00:00' AND reading_ts_utc <= TIMESTAMP '2026-10-27 22:00:00'
),
gsteps AS (
    SELECT site_id, run_hours_meter AS v,
           LAG(run_hours_meter) OVER (PARTITION BY site_id ORDER BY reading_ts_utc) AS pv
    FROM gr
),
gen AS (
    SELECT site_id,
           SUM(CASE WHEN pv IS NULL THEN 0 WHEN v < pv THEN v ELSE v - pv END) AS run_hours
    FROM gsteps GROUP BY site_id
)
, tk_rows AS (
    SELECT c.site_id
    FROM all_inst c
    WHERE c.alarm_name <> 'GENERATOR RUNNING'
      AND c.start_ts >= TIMESTAMP '2026-10-26 22:00:00' AND c.start_ts < TIMESTAMP '2026-10-27 22:00:00'
      AND NOT EXISTS (
      SELECT 1
      FROM alarm_correlation r
      JOIN all_inst p ON p.alarm_name = r.parent_alarm AND p.site_id = c.site_id
      WHERE r.child_alarm = c.alarm_name
        AND p.start_ts <= c.start_ts
        AND (p.end_ts IS NULL OR p.end_ts > c.start_ts))
),
fan AS (
    SELECT s.site_id, SUM(om.mins) AS m, COUNT(tr.site_id) AS t
    FROM sites s
    LEFT JOIN om ON om.site_id = s.site_id
    LEFT JOIN tk_rows tr ON tr.site_id = s.site_id
    GROUP BY s.site_id
)
SELECT s.site_id,
       ROUND(COALESCE(fan.m, 0), 2) AS outage_minutes,
       ROUND(av.avail_pct, 3) AS network_availability_pct,
       fan.t AS tickets,
       ROUND(COALESCE(traffic.gb, 0), 3) AS data_gb,
       CASE WHEN s.power_type = 'GRID_GEN' THEN ROUND(COALESCE(gen.run_hours, 0), 2) END AS generator_run_hours,
       COALESCE(worst.cause, 'NONE') AS worst_root_cause,
       CASE WHEN COALESCE(fan.m, 0) >= 60 OR av.avail_pct < 99 THEN 'RED'
            WHEN COALESCE(fan.m, 0) > 0 OR fan.t > 0 THEN 'AMBER'
            ELSE 'GREEN' END AS status
FROM sites s
LEFT JOIN av      ON av.site_id = s.site_id
LEFT JOIN omin    ON omin.site_id = s.site_id
LEFT JOIN worst   ON worst.site_id = s.site_id
LEFT JOIN tk      ON tk.site_id = s.site_id
LEFT JOIN traffic ON traffic.site_id = s.site_id
LEFT JOIN gen     ON gen.site_id = s.site_id
LEFT JOIN fan     ON fan.site_id = s.site_id

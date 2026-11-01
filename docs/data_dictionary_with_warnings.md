# Inyenyeri Telecom NOC: Daily Operations Report Data Guide

<!-- Variant "with_warnings": the earlier version of the guide, which also
points at every pitfall ("never order by event_id", "overlapping alarms count
once", ...). Kept only to measure how much those warnings help
(run_eval.py --guide with_warnings). The eval itself uses data_dictionary.md.
The comment is removed before the guide is sent to a model. -->

Inyenyeri Telecom is a (fictional) mobile operator in Rwanda with 2G, 3G and
4G radio sites. Every morning the NOC produces one **daily operations report**
from raw exports of the network management system: voice KPIs, cell
availability, data traffic, worst cells, site outages with root cause,
network availability, trouble tickets, battery backup, generator usage,
major incidents and power exposure. The exports below are loaded into DuckDB. All data is
synthetic.

## Global conventions

- **G1. Time.** Columns ending in `_utc` are `TIMESTAMP` values in UTC. The
  report uses **Kigali local time, UTC+2 all year (no daylight saving)**.
- **G2. Report day.** The daily report covers the local date **2026-10-27**,
  which is the UTC interval from `2026-10-26 22:00:00` (inclusive) to
  `2026-10-27 22:00:00` (exclusive), unless a rule says otherwise.
- **G3.** The exports cover a wider window (about 2026-10-26 16:00 to
  2026-10-28 04:00 UTC), so they contain data outside the report day.

## Inventory tables

`sites(site_id, site_name, district, power_type)`: one row per site.
`power_type` is `GRID`, `GRID_GEN` (grid with a backup generator) or
`SOLAR_HYBRID`.

`cells(cell_id, site_id, technology, sector)`: one row per cell.
`technology` is `2G`, `3G` or `4G`.

## Table `pm_cell_15min` (performance counters)

One row per collected counter file (a ROP: result output period of 15
minutes) per cell.

| column | type | meaning |
|---|---|---|
| cell_id | VARCHAR | Cell |
| ne_period_start | TIMESTAMP | Start of the 15 minute period **as stamped by the network element's clock** (see P2) |
| collected_at_utc | TIMESTAMP | When the management system collected the file (always correct UTC) |
| call_attempts | INTEGER | Voice call setup attempts (NULL for 4G cells) |
| call_setup_success | INTEGER | Successful voice call setups (NULL for 4G cells) |
| call_drops | INTEGER | Abnormally released (dropped) voice calls (NULL for 4G cells) |
| data_volume_mb | DOUBLE | Data traffic in megabytes |
| unavailable_seconds | INTEGER | Seconds of the period the cell was out of service (0 to 900) |

Rules:

- **P1. Clock configuration.** Table
  `ne_clock_config(site_id, clock_mode, valid_from_utc, valid_to_utc)` says
  how each site's network elements stamp `ne_period_start`. `valid_from_utc`
  is inclusive, `valid_to_utc` is exclusive, NULL means still valid. Some
  sites were wrongly configured to Kigali time and were fixed on 2026-10-27.
- **P2. True period start.** For a counter row, use the clock configuration
  row of the cell's site that is valid **at the row's `collected_at_utc`**.
  If `clock_mode` is `UTC`, the true UTC period start equals
  `ne_period_start`. If it is `LOCAL`, the true UTC period start is
  `ne_period_start` minus 2 hours.
- **P3. Which day.** A counter row belongs to the report day when its true
  UTC period start falls inside the report day interval (G2).
- **P4. Re-collected files.** A cell and true period start can have more than
  one row when a truncated file was collected again. Keep only the row with
  the **latest `collected_at_utc`**; earlier rows for the same cell and true
  period start are discarded.
- **P5. Missing files.** Some periods have no row at all: the collection
  failed, the network element was disconnected from the management system,
  or the whole site was down and could not produce a file. Counter KPIs (K1 to
  K5) ignore missing periods: a missing period is "no data", not zero traffic.
  Only the network availability of rule N1 fills missing periods, using alarms.

KPI definitions (used everywhere in the report):

- **K1. Call setup success rate (CSSR) %** = 100 × Σ `call_setup_success` ÷
  Σ `call_attempts`.
- **K2. Call drop rate (CDR) %** = 100 × Σ `call_drops` ÷
  Σ `call_setup_success`.
- **K3. Counter availability %** (availability seen in the counters) =
  100 × Σ (900 − `unavailable_seconds`) ÷ (900 × number of collected
  periods). Missing periods are excluded from both the numerator and the
  denominator.
- **K4. Aggregation.** Always sum the counters over all cells and periods in
  the group first, then compute the ratio once. Never average percentages of
  cells or periods.
- **K5. Data volume.** 1 GB = 1024 MB.

## Table `alarm_events`

One row per alarm message from the network.

| column | type | meaning |
|---|---|---|
| event_id | VARCHAR | Message identifier (assigned in order of arrival) |
| site_id | VARCHAR | Site |
| alarm_name | VARCHAR | `SITE DOWN`, `MAINS FAILURE`, `BATTERY LOW VOLTAGE`, `GENERATOR RUNNING`, `RECTIFIER FAULT`, `LINK DOWN`, `NE DISCONNECTED`, `HIGH TEMPERATURE` |
| event_type | VARCHAR | `RAISE` or `CLEAR` |
| event_ts_utc | TIMESTAMP | When the condition started or ended on site |
| received_at_utc | TIMESTAMP | When the NOC received the message (can be very late) |

Rules:

- **L1. Ordering.** Order a site's messages for one alarm name by
  `event_ts_utc`. Never order by `event_id` or `received_at_utc`, which follow
  arrival order.
- **L2. Alarm instances.** For each site and alarm name, a `RAISE` while the
  alarm is not active starts an instance. A `RAISE` while the alarm is already
  active is a duplicate re-send and is ignored. A `CLEAR` while active ends the
  instance. A `CLEAR` while not active belongs to an alarm raised before the
  export window and is ignored. An instance with no `CLEAR` is still active
  after the end of the export.
- **L3. Site outages.** A site outage is built from `SITE DOWN` instances.
  Two consecutive `SITE DOWN` instances of the same site are merged into one
  outage when the time from the first one's clear to the next one's raise is
  **less than 5 minutes** (a flap). A merged outage runs from its first raise
  to its last clear, including the short gaps.
- **L4. Outage minutes.** The outage minutes of the report day are the
  minutes of the outage that fall inside the report day interval. An outage
  still active (no clear) counts until the end of the report day.
- **L5. Root cause.** At the start time of a (merged) outage: if a
  `MAINS FAILURE` or `BATTERY LOW VOLTAGE` instance is active, the root cause
  is `POWER`; otherwise if a `LINK DOWN` instance is active, it is
  `TRANSMISSION`; otherwise it is `EQUIPMENT`. An instance is active at time t
  when it was raised at or before t and is not cleared at t (cleared after t,
  or never cleared). Only alarms of the same site count.

## Network availability (alarms and counters together)

- **N1. Network availability.** Every cell in `cells` has 96 periods of 15
  minutes in the report day (true UTC period starts from 2026-10-26 22:00:00 to
  2026-10-27 21:45:00). For each cell and period:
  - if a counter row exists (after P1 to P4), the available seconds are
    900 − `unavailable_seconds`;
  - if no counter row exists, the available seconds are 900 minus the seconds
    of the period covered by the site's outages (L3, merged; an outage with
    no clear lasts beyond the end of the day). If no outage covers the
    period, the file was lost for another reason and the period counts as
    fully available (900).

  Network availability % of a group of cells = 100 × Σ available seconds ÷
  (900 × 96 × number of cells in the group).

## Trouble tickets (alarm correlation)

Table `alarm_correlation(child_alarm, parent_alarm)` lists which alarms are
consequences of which others.

- **W1. Instances.** Use alarm instances (L2). For `SITE DOWN`, use the merged
  outages of L3 instead of the individual instances (start = outage start,
  end = outage end).
- **W2. Child alarms.** An instance is a child when, on the same site, an
  instance of one of its parent alarms (per `alarm_correlation`) is active at
  the child's start (raised at or before it, and not cleared at that moment).
  It does not matter whether the parent is itself a child of another alarm.
- **W3. Tickets.** Every instance that is not a child opens one trouble
  ticket, except `GENERATOR RUNNING`, which is informational and never opens
  a ticket. A ticket belongs to the report day when the instance starts inside
  the report day interval.

## Battery backup

- **B1. Battery backup time.** For each site outage (L3) that overlaps the
  report day and has a `MAINS FAILURE` instance active at its start (L5
  definition of active), the battery backup time is the time from the start
  of that `MAINS FAILURE` instance to the start of the outage, minus the time
  within that interval during which a `GENERATOR RUNNING` instance of the same
  site was active (the generator was carrying the site, not the batteries).
  The interval is not cut at the report day boundaries.

## Major incidents

- **M1. Concurrent outages.** For a district, the number of its sites in an
  outage at time t counts the merged outages (L3) of its sites that cover t.
  An outage covers the half-open interval [start, end): it covers its start
  and not its end. An outage with no clear covers every time after its start.
- **M2. Simultaneous changes.** When several outages of a district start or
  end at the same timestamp, they are all applied together before the count is
  evaluated: a site recovering at t and another going down at t leave the
  count unchanged.
- **M3. Major incident.** A major incident of a district is a maximal period
  during which its count is at least 3. It starts at the timestamp where the
  count reaches 3 or more and ends at the first later timestamp where the count
  falls below 3 (no end if it never does). It belongs to the report day when
  its start is inside the report day interval.

## Power exposure

- **E1. Power alarm minutes.** The minutes of the report day during which at
  least one `MAINS FAILURE`, `BATTERY LOW VOLTAGE` or `RECTIFIER FAULT` instance
  (L2) of the site is active. Overlapping alarms count once.
- **E2. Unprotected minutes.** The minutes of the report day during which a
  `MAINS FAILURE` instance of the site is active and no `GENERATOR RUNNING`
  instance of the same site is active.
- **E3.** For E1 and E2 an instance is active from its raise (included) to its
  clear (excluded); an instance with no clear stays active after the end of
  the report day. Only time inside the report day interval counts.

## Table `genset_readings`

`genset_readings(site_id, reading_ts_utc, run_hours_meter)`: hourly readings
of the cumulative generator run-hour meter at `GRID_GEN` sites. Some hourly
readings are missing and some are duplicated (polled twice).

- **R1. Daily run hours.** Take the site's readings with `reading_ts_utc`
  inside the report day interval, **including both ends**
  (`2026-10-26 22:00:00` and `2026-10-27 22:00:00`). Duplicate readings at the
  same timestamp count once. Order them by time. For each pair of consecutive
  readings, the run time is the later value minus the earlier value, except
  when the later value is smaller: then the meter was reset to 0 between the
  two readings and the run time is the later value itself. Daily run hours are
  the sum over all consecutive pairs.

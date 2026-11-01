# Inyenyeri Telecom NOC: Daily Operations Report Data Guide

Inyenyeri Telecom is a (fictional) mobile operator in Rwanda with 2G, 3G and
4G radio sites. Every morning the NOC produces one daily operations report
from raw exports of the network management system. The exports below are
loaded into DuckDB. This guide documents the exports and the definitions used
in the report. All data is synthetic.

## Global conventions

- **G1. Time.** Columns ending in `_utc` hold UTC times. Kigali local time is
  UTC+2 all year (no daylight saving).
- **G2. Report day.** The daily report covers the Kigali local date
  **2026-10-27**. A moment belongs to the report day when its Kigali local
  time falls on that date.
- **G3.** The exports cover about a day and a half around the report day.

## Inventory tables

`sites(site_id, site_name, district, power_type)`: one row per site.
`power_type` is `GRID`, `GRID_GEN` (grid with a backup generator) or
`SOLAR_HYBRID`.

`cells(cell_id, site_id, technology, sector)`: one row per cell.
`technology` is `2G`, `3G` or `4G`.

## Table `pm_cell_15min` (performance counters)

The network elements produce one counter file per cell for every 15 minute
period. The management system collects the files. A period belongs to the
report day when its start does.

| column | type | meaning |
|---|---|---|
| cell_id | VARCHAR | Cell |
| ne_period_start | TIMESTAMP | Start of the 15 minute period, in the time of the network element's clock (P1) |
| collected_at_utc | TIMESTAMP | When the management system collected the file |
| call_attempts | INTEGER | Voice call setup attempts (NULL for 4G cells) |
| call_setup_success | INTEGER | Successful voice call setups (NULL for 4G cells) |
| call_drops | INTEGER | Abnormally released (dropped) voice calls (NULL for 4G cells) |
| data_volume_mb | DOUBLE | Data traffic in megabytes |
| unavailable_seconds | INTEGER | Seconds of the period the cell was out of service (0 to 900) |

- **P1. Network element clocks.** Table
  `ne_clock_config(site_id, clock_mode, valid_from_utc, valid_to_utc)` gives
  the clock mode of each site's network elements over time (`valid_from_utc`
  included, `valid_to_utc` excluded, NULL meaning still valid). In mode `UTC`
  the network elements write `ne_period_start` in UTC; in mode `LOCAL` they
  write it in Kigali local time. The mode that applies to a file is the one
  valid when the file was collected.
- **P2. Re-collection.** The management system sometimes collects a file
  again. Two files of a cell report the same period when they cover the same
  15 minutes of real time; of those, the most recently collected one replaces
  the others.
- **P3. Missing files.** A period has no file when the collection failed, when
  the network element was disconnected from the management system, or when
  the whole site was down and could not produce files.

Counter KPIs of a group of cells and periods are computed over the files of
the group:

- **K1. Call setup success rate (CSSR) %** = 100 × Σ `call_setup_success` ÷
  Σ `call_attempts`.
- **K2. Call drop rate (CDR) %** = 100 × Σ `call_drops` ÷
  Σ `call_setup_success`.
- **K3. Counter availability %** = 100 × Σ (900 − `unavailable_seconds`) ÷
  (900 × number of files).
- **K4. Data volume.** 1 GB = 1024 MB.

## Table `alarm_events`

One row per alarm message from the network.

| column | type | meaning |
|---|---|---|
| event_id | VARCHAR | Message identifier |
| site_id | VARCHAR | Site |
| alarm_name | VARCHAR | `SITE DOWN`, `MAINS FAILURE`, `BATTERY LOW VOLTAGE`, `GENERATOR RUNNING`, `RECTIFIER FAULT`, `LINK DOWN`, `NE DISCONNECTED`, `HIGH TEMPERATURE` |
| event_type | VARCHAR | `RAISE` or `CLEAR` |
| event_ts_utc | TIMESTAMP | When the condition started or ended on site |
| received_at_utc | TIMESTAMP | When the NOC received the message |

- **L1. Alarm state.** Each alarm (a site and an alarm name) is either active
  or not. Its messages, taken in the order of `event_ts_utc`, change its
  state: a `RAISE` makes it active, a `CLEAR` makes it not active. Its state
  before its first message in the export is taken as not active.
- **L2. Alarm instances.** An alarm instance is a period during which an alarm
  is active: it starts at the `RAISE` that made the alarm active and ends at
  the `CLEAR` that made it not active. An instance whose alarm is still active
  at the end of the export has no end. An instance is active at time t when it
  started at or before t and has not ended at t (ends after t, or has no end).
- **L3. Site outages.** The `SITE DOWN` instances of a site form its outages:
  an instance that starts less than 5 minutes after the end of the previous
  `SITE DOWN` instance of the site belongs to the same outage. An outage runs
  from the start of its first instance to the end of its last instance (no end
  if that instance has no end), and is active at time t in the same sense as
  an instance.
- **L4. Outage minutes.** The outage minutes of the report day are the minutes
  of the report day during which the site is in an outage.
- **L5. Root cause.** The root cause of an outage is `POWER` if a
  `MAINS FAILURE` or `BATTERY LOW VOLTAGE` instance of the same site is active
  at the outage start; otherwise `TRANSMISSION` if a `LINK DOWN` instance of
  the same site is active then; otherwise `EQUIPMENT`.

## Network availability

- **N1. Network availability.** Network availability measures the time the
  cells were in service. A cell's out-of-service seconds in a period are given
  by its counter file when there is one. When a period has no file, the cell
  was out of service exactly while its site was in an outage (L3) during that
  period. Network availability % of a group of cells = 100 × in-service
  seconds ÷ (900 × 96 × number of cells in the group), over all cells of the
  group in `cells` and all 96 periods of the report day.

## Trouble tickets

Table `alarm_correlation(child_alarm, parent_alarm)` lists which alarms are
consequences of which others.

- **W1.** For tickets, the instances (L2) of `SITE DOWN` are replaced by the
  outages (L3) of the site.
- **W2. Child alarms.** An instance or outage is a child when, on the same
  site, an instance or outage of one of its parent alarms is active at its
  start. Whether the parent is itself a child does not matter.
- **W3. Tickets.** Every instance or outage that is not a child opens one
  trouble ticket, except `GENERATOR RUNNING`, which is informational. A ticket
  is opened at the start of its instance or outage.

## Battery backup

- **B1. Battery backup time.** For an outage with a `MAINS FAILURE` instance of
  the same site active at its start, the battery backup time is the time from
  the start of that `MAINS FAILURE` instance to the start of the outage during
  which no `GENERATOR RUNNING` instance of the site was active. This time is
  counted in full, whatever the report day.

## Major incidents

- **M1. Concurrent outages.** The count of a district at time t is the number
  of its sites with an outage (L3) active at t.
- **M2. Major incident.** A major incident of a district is a maximal period
  during which its count is at least 3. Its start and end are the bounds of
  that period (no end if the count never falls below 3 again).

## Power exposure

- **E1. Power alarm minutes.** The minutes of the report day during which at
  least one `MAINS FAILURE`, `BATTERY LOW VOLTAGE` or `RECTIFIER FAULT`
  instance of the site is active.
- **E2. Unprotected minutes.** The minutes of the report day during which a
  `MAINS FAILURE` instance of the site is active and no `GENERATOR RUNNING`
  instance of the site is active.

## Table `genset_readings`

`genset_readings(site_id, reading_ts_utc, run_hours_meter)`: hourly readings
of the cumulative run-hour meter of the generator at `GRID_GEN` sites. Some
hourly readings are missing and some were polled twice.

- **R1. Generator run hours.** A meter counts the cumulative hours its
  generator has run. When a meter is replaced, the new meter starts at 0: a
  reading lower than the previous reading means the meter was replaced between
  the two readings, and the run time between those two readings is the later
  reading. The run hours of the report day are the run time from the reading
  at the start of the report day to the reading at its end.

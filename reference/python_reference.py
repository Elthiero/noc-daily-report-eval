"""Independent reference implementation in plain Python (no SQL, no DuckDB).

Reads the CSV exports directly and applies the data guide rules step by step,
the way an analyst would in a script or spreadsheet. validate_graders.py checks
that every answer equals the reference SQL answer.
"""
import csv
import datetime as dt
from collections import defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "generated"
FMT = "%Y-%m-%d %H:%M:%S"
D_START = dt.datetime(2026, 10, 26, 22, 0)
D_END = dt.datetime(2026, 10, 27, 22, 0)


def _read(name):
    with open(DATA / f"{name}.csv", newline="") as f:
        return list(csv.DictReader(f))


def _ts(s):
    return dt.datetime.strptime(s, FMT) if s else None


def _int(s):
    return int(s) if s != "" else None


# ------------------------------------------------------------------ counters
def day_counters():
    """Rules P1 to P5 and G2: one row per cell and true period on the report day."""
    cells = {c["cell_id"]: c for c in _read("cells")}
    sites = {s["site_id"]: s for s in _read("sites")}
    clock = defaultdict(list)
    for r in _read("ne_clock_config"):
        clock[r["site_id"]].append((_ts(r["valid_from_utc"]), _ts(r["valid_to_utc"]), r["clock_mode"]))
    best = {}
    for r in _read("pm_cell_15min"):
        site = cells[r["cell_id"]]["site_id"]
        coll = _ts(r["collected_at_utc"])
        modes = [m for vf, vt, m in clock[site] if vf <= coll and (vt is None or coll < vt)]
        assert len(modes) == 1
        period = _ts(r["ne_period_start"]) - (dt.timedelta(hours=2) if modes[0] == "LOCAL" else dt.timedelta(0))
        key = (r["cell_id"], period)
        if key not in best or coll > best[key]["coll"]:
            best[key] = {"coll": coll, "period": period, "row": r}
    out = []
    for (cell_id, period), v in best.items():
        if D_START <= period < D_END:
            r = v["row"]
            c = cells[cell_id]
            out.append({"cell_id": cell_id, "period": period, "technology": c["technology"],
                        "district": sites[c["site_id"]]["district"],
                        "att": _int(r["call_attempts"]), "succ": _int(r["call_setup_success"]),
                        "drops": _int(r["call_drops"]), "mb": float(r["data_volume_mb"]),
                        "unavail": int(r["unavailable_seconds"])})
    return out


def t01():
    agg = defaultdict(lambda: [0, 0, 0])
    for r in day_counters():
        if r["technology"] in ("2G", "3G"):
            a = agg[(r["district"], r["technology"])]
            a[0] += r["att"]
            a[1] += r["succ"]
            a[2] += r["drops"]
    rows = [(d, t, round(100 * s / a, 2), round(100 * dr / s, 2)) for (d, t), (a, s, dr) in agg.items()]
    return ["district", "technology", "cssr_pct", "cdr_pct"], rows


def t02():
    agg = defaultdict(lambda: [0, 0])
    for r in day_counters():
        agg[r["cell_id"]][0] += 1
        agg[r["cell_id"]][1] += 900 - r["unavail"]
    rows = [(c, n, round(100 * up / (900 * n), 2)) for c, (n, up) in agg.items()]
    return ["cell_id", "collected_rops", "availability_pct"], rows


def t03():
    agg = defaultdict(float)
    for r in day_counters():
        agg[(r["district"], r["technology"])] += r["mb"]
    return ["district", "technology", "data_gb"], [(d, t, round(v / 1024, 3)) for (d, t), v in agg.items()]


def t04():
    agg = defaultdict(lambda: [0, 0])
    for r in day_counters():
        if r["technology"] in ("2G", "3G"):
            agg[r["cell_id"]][0] += r["succ"]
            agg[r["cell_id"]][1] += r["drops"]
    eligible = [(c, s, d) for c, (s, d) in agg.items() if s >= 500]
    eligible.sort(key=lambda x: (-x[2] / x[1], x[0]))
    rows = [(i + 1, c, s, round(100 * d / s, 2)) for i, (c, s, d) in enumerate(eligible[:10])]
    return ["report_rank", "cell_id", "call_setup_success", "drop_rate_pct"], rows


# ------------------------------------------------------------------ alarms
def alarm_instances():
    """Rule L1 and L2: a small state machine per site and alarm name."""
    msgs = defaultdict(list)
    for r in _read("alarm_events"):
        msgs[(r["site_id"], r["alarm_name"])].append((_ts(r["event_ts_utc"]), r["event_type"]))
    inst = defaultdict(list)  # (site, alarm) -> [[start, end_or_None]]
    for key, evs in msgs.items():
        times = [t for t, _ in evs]
        assert len(times) == len(set(times)), f"ambiguous ordering for {key}"
        active = None
        for t, typ in sorted(evs):
            if typ == "RAISE" and active is None:
                active = [t, None]
                inst[key].append(active)
            elif typ == "CLEAR" and active is not None:
                active[1] = t
                active = None
    return inst


def outages():
    """Rule L3: merge SITE DOWN instances separated by less than 5 minutes."""
    inst = alarm_instances()
    result = []
    for (site, name), lst in inst.items():
        if name != "SITE DOWN":
            continue
        merged = []
        for s, e in sorted(lst, key=lambda x: x[0]):
            if merged and merged[-1][1] is not None and s - merged[-1][1] < dt.timedelta(minutes=5):
                merged[-1][1] = e
            else:
                merged.append([s, e])
        for s, e in merged:
            if s < D_END and (e is None or e > D_START):
                result.append((site, s, e))
    return result, inst


def t05():
    outs, _ = outages()
    agg = defaultdict(lambda: [0, 0.0])
    for site, s, e in outs:
        end = min(e or D_END, D_END)
        agg[site][0] += 1
        agg[site][1] += (end - max(s, D_START)).total_seconds() / 60
    return ["site_id", "outage_count", "outage_minutes"], [(k, n, round(m, 2)) for k, (n, m) in agg.items()]


def t06():
    outs, inst = outages()

    def active(site, names, t):
        return any(s <= t and (e is None or e > t)
                   for n in names for s, e in inst.get((site, n), []))

    rows = []
    for site, s, _ in outs:
        if active(site, ["MAINS FAILURE", "BATTERY LOW VOLTAGE"], s):
            cause = "POWER"
        elif active(site, ["LINK DOWN"], s):
            cause = "TRANSMISSION"
        else:
            cause = "EQUIPMENT"
        rows.append((site, s, cause))
    return ["site_id", "outage_start_utc", "root_cause"], rows


# ------------------------------------------------------------------ generators
def t07():
    gen_sites = [s["site_id"] for s in _read("sites") if s["power_type"] == "GRID_GEN"]
    readings = defaultdict(dict)
    for r in _read("genset_readings"):
        t = _ts(r["reading_ts_utc"])
        if D_START <= t <= D_END:
            readings[r["site_id"]][t] = float(r["run_hours_meter"])
    rows = []
    for site in gen_sites:
        vals = [v for _, v in sorted(readings[site].items())]
        total = 0.0
        for prev, cur in zip(vals, vals[1:]):
            total += cur if cur < prev else cur - prev
        rows.append((site, round(total, 2)))
    return ["site_id", "run_hours"], rows


# ------------------------------------------------------------------ hard tier
def t08():
    """Rule N1: counters where present, alarm outages where files are missing."""
    cells = _read("cells")
    sites = {s["site_id"]: s for s in _read("sites")}
    rows = {(r["cell_id"], r["period"]): r for r in _day_rows_keyed()}
    merged_by_site = defaultdict(list)
    for site, s, e in _all_merged_outages():
        merged_by_site[site].append((s, e))
    far = dt.datetime(9999, 12, 31)
    periods = [D_START + dt.timedelta(minutes=15 * i) for i in range(96)]
    agg = defaultdict(lambda: [0, 0])
    for c in cells:
        district = sites[c["site_id"]]["district"]
        for p0 in periods:
            p1 = p0 + dt.timedelta(minutes=15)
            r = rows.get((c["cell_id"], p0))
            if r is not None:
                a = 900 - r["unavail"]
            else:
                down = sum(max(0.0, (min(e or far, p1) - max(s, p0)).total_seconds())
                           for s, e in merged_by_site[c["site_id"]])
                a = 900 - min(900, down)
            agg[district][0] += a
            agg[district][1] += 900
    return ["district", "network_availability_pct"], [(d, round(100 * a / t, 3)) for d, (a, t) in agg.items()]


def _day_rows_keyed():
    out = []
    for r in day_counters():
        out.append(dict(r, period=r["period"]))
    return out


def _all_merged_outages():
    inst = alarm_instances()
    result = []
    for (site, name), lst in inst.items():
        if name != "SITE DOWN":
            continue
        merged = []
        for s, e in sorted(lst, key=lambda x: x[0]):
            if merged and merged[-1][1] is not None and s - merged[-1][1] < dt.timedelta(minutes=5):
                merged[-1][1] = e
            else:
                merged.append([s, e])
        result += [(site, s, e) for s, e in merged]
    return result


def t09():
    """Rules W1 to W3."""
    inst = alarm_instances()
    all_inst = defaultdict(list)       # (site, alarm) -> [(start, end)]
    for (site, name), lst in inst.items():
        if name != "SITE DOWN":
            all_inst[(site, name)] = [(s, e) for s, e in lst]
    for site, s, e in _all_merged_outages():
        all_inst[(site, "SITE DOWN")].append((s, e))
    parents = defaultdict(list)
    for r in _read("alarm_correlation"):
        parents[r["child_alarm"]].append(r["parent_alarm"])
    rows = []
    for (site, name), lst in all_inst.items():
        if name == "GENERATOR RUNNING":
            continue
        for s, _ in lst:
            if not (D_START <= s < D_END):
                continue
            is_child = any(ps <= s and (pe is None or pe > s)
                           for par in parents.get(name, []) for ps, pe in all_inst.get((site, par), []))
            if not is_child:
                rows.append((site, name, s))
    return ["site_id", "alarm_name", "raised_at_utc"], rows


def t10():
    """Rule B1."""
    outs, inst = outages()
    rows = []
    for site, o_start, _ in outs:
        mains = [(s, e) for s, e in inst.get((site, "MAINS FAILURE"), [])
                 if s <= o_start and (e is None or e > o_start)]
        if not mains:
            continue
        m_start = mains[0][0]
        gen = sum(max(0.0, (min(e or o_start, o_start) - max(s, m_start)).total_seconds())
                  for s, e in inst.get((site, "GENERATOR RUNNING"), []))
        rows.append((site, o_start, round(((o_start - m_start).total_seconds() - gen) / 60, 2)))
    return ["site_id", "outage_start_utc", "battery_minutes"], rows


SOLVERS = {
    "T01_voice_kpis": t01,
    "T02_cell_availability": t02,
    "T03_data_traffic": t03,
    "T04_worst_cells": t04,
    "T05_site_outages": t05,
    "T06_outage_root_cause": t06,
    "T07_generator_run_hours": t07,
    "T08_network_availability": t08,
    "T09_trouble_tickets": t09,
    "T10_battery_backup": t10,
}


def solve(task_id):
    return SOLVERS[task_id]()

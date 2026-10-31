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


# ------------------------------------------------------------------ expert tier
FAR = dt.datetime(9999, 12, 31)


def t12():
    """Rules M1 to M3: sweep over outage starts and ends per district."""
    sites = {r["site_id"]: r for r in _read("sites")}
    by_d = defaultdict(list)
    for site, s, e in _all_merged_outages():
        by_d[sites[site]["district"]].append((site, s, e))
    rows = []
    for district, outs in by_d.items():
        delta = defaultdict(int)
        for _, s, e in outs:
            delta[s] += 1
            if e is not None:
                delta[e] -= 1
        times = sorted(delta)
        count, timeline = 0, []
        for t in times:                       # M2: all changes at t together
            count += delta[t]
            timeline.append((t, count))
        i = 0
        while i < len(timeline):
            t, c = timeline[i]
            prev = timeline[i - 1][1] if i else 0
            if c >= 3 and prev < 3:
                start, peak, j = t, c, i + 1
                while j < len(timeline) and timeline[j][1] >= 3:
                    peak = max(peak, timeline[j][1])
                    j += 1
                end = timeline[j][0] if j < len(timeline) else None
                affected = {site for site, s, e in outs
                            if s < (end or FAR) and (e is None or e > start)}
                if D_START <= start < D_END:
                    rows.append((district, start, end, peak, len(affected)))
                i = j
            else:
                i += 1
    return ["district", "incident_start_utc", "incident_end_utc", "max_concurrent_sites", "sites_affected"], rows


def _active_seconds(intervals, cond_intervals=None):
    """Seconds inside the report day covered by the union of `intervals`,
    excluding time covered by the union of `cond_intervals`."""
    pts = {D_START, D_END}
    for s, e in intervals + (cond_intervals or []):
        pts.update(x for x in (s, e or FAR) if D_START < x < D_END)
    pts = sorted(pts)
    total = 0.0
    for a, b in zip(pts, pts[1:]):
        on = any(s <= a and (e is None or e > a) for s, e in intervals)
        off = any(s <= a and (e is None or e > a) for s, e in (cond_intervals or []))
        if on and not off:
            total += (b - a).total_seconds()
    return total


def t13():
    """Rules E1 to E3."""
    inst = alarm_instances()
    sites = {site for site, _ in inst}
    rows = []
    for site in sites:
        power = [tuple(x) for n in ("MAINS FAILURE", "BATTERY LOW VOLTAGE", "RECTIFIER FAULT")
                 for x in inst.get((site, n), [])]
        mains = [tuple(x) for x in inst.get((site, "MAINS FAILURE"), [])]
        gen = [tuple(x) for x in inst.get((site, "GENERATOR RUNNING"), [])]
        p = _active_seconds(power)
        if p > 0:
            rows.append((site, round(p / 60, 2), round(_active_seconds(mains, gen) / 60, 2)))
    return ["site_id", "power_alarm_minutes", "unprotected_minutes"], rows


def t11():
    """Full site daily report, assembled from the single-rule solutions above."""
    sites = _read("sites")
    cells_by_site = defaultdict(list)
    for c in _read("cells"):
        cells_by_site[c["site_id"]].append(c["cell_id"])
    counters = {(r["cell_id"], r["period"]): r for r in day_counters()}
    merged = defaultdict(list)
    for site, s, e in _all_merged_outages():
        merged[site].append((s, e))
    periods = [D_START + dt.timedelta(minutes=15 * i) for i in range(96)]
    _, roots = t06()
    _, tickets = t09()
    _, gens = t07()
    gen_hours = {site: h for site, h in gens}
    ticket_count = defaultdict(int)
    for site, _, _ in tickets:
        ticket_count[site] += 1
    cause_at = {(site, start): cause for site, start, cause in roots}
    outs, _ = outages()
    rows = []
    for s in sites:
        sid = s["site_id"]
        avail = total = 0
        gb = 0.0
        for cell in cells_by_site[sid]:
            for p0 in periods:
                r = counters.get((cell, p0))
                if r is not None:
                    avail += 900 - r["unavail"]
                    gb += r["mb"]
                else:
                    p1 = p0 + dt.timedelta(minutes=15)
                    down = sum(max(0.0, (min(e or FAR, p1) - max(o, p0)).total_seconds())
                               for o, e in merged[sid])
                    avail += 900 - min(900, down)
                total += 900
        pct = 100 * avail / total
        mine = [(o, (min(e or D_END, D_END) - max(o, D_START)).total_seconds() / 60)
                for site, o, e in outs if site == sid]
        minutes = sum(m for _, m in mine)
        if mine:
            worst_start = sorted(mine, key=lambda x: (-x[1], x[0]))[0][0]
            worst = cause_at[(sid, worst_start)]
        else:
            worst = "NONE"
        tk = ticket_count[sid]
        if minutes >= 60 or pct < 99:
            status = "RED"
        elif minutes > 0 or tk > 0:
            status = "AMBER"
        else:
            status = "GREEN"
        gen = gen_hours.get(sid) if s["power_type"] == "GRID_GEN" else None
        rows.append((sid, round(minutes, 2), round(pct, 3), tk, round(gb / 1024, 3), gen, worst, status))
    return ["site_id", "outage_minutes", "network_availability_pct", "tickets", "data_gb",
            "generator_run_hours", "worst_root_cause", "status"], rows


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
    "T11_site_daily_report": t11,
    "T12_major_incidents": t12,
    "T13_power_exposure": t13,
}


def solve(task_id):
    return SOLVERS[task_id]()

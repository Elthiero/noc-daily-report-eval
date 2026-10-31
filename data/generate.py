"""Deterministic synthetic data generator for the NOC daily report eval.

Creates one day and a half of raw exports from the network management system
of a fictional Rwandan mobile operator ("Inyenyeri Telecom"): site and cell
inventory, 15-minute performance counters (ROPs), alarm events and generator
run-hour meter readings. All data is synthetic.

The data deliberately contains the problems documented in
docs/data_dictionary.md: missing ROP files, re-collected ROP files with
corrected counters, network elements whose clock reported Kigali time instead
of UTC until it was fixed, alarm floods with duplicate raises, orphan clears,
flapping alarms and outages crossing midnight, and generator meters that were
reset.

Same SEED, same bytes: judges can regenerate the dataset and verify it.

Usage: python data/generate.py
"""
import csv
import datetime as dt
import random
from pathlib import Path

SEED = 20261027
OUT = Path(__file__).parent / "generated"

T = dt.datetime
H = dt.timedelta(hours=1)
M = dt.timedelta(minutes=1)
ROP = dt.timedelta(minutes=15)

WIN_START = T(2026, 10, 26, 16, 0)   # export window, UTC
WIN_END = T(2026, 10, 28, 4, 0)
D_START = T(2026, 10, 26, 22, 0)     # report day 2026-10-27 in Kigali, as UTC
D_END = T(2026, 10, 27, 22, 0)
CLOCK_FIX = T(2026, 10, 27, 9, 0)    # NTP / time zone fix on the misconfigured NEs

DISTRICTS = ["Gasabo", "Kicukiro", "Nyarugenge", "Musanze", "Huye",
             "Rubavu", "Rwamagana", "Nyagatare"]
FMT = "%Y-%m-%d %H:%M:%S"

# Traffic shape by Kigali local hour
PROFILE = [0.15, 0.10, 0.08, 0.07, 0.08, 0.15, 0.35, 0.60, 0.80, 0.90, 0.95, 1.00,
           1.00, 0.95, 0.90, 0.90, 0.95, 1.00, 1.05, 1.10, 1.00, 0.80, 0.50, 0.30]


def ts(d):
    return d.strftime(FMT) if d else ""


def overlap(a0, a1, b0, b1):
    s = (min(a1, b1) - max(a0, b0)).total_seconds()
    return max(0.0, s)


def main():
    rng = random.Random(SEED)
    OUT.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ sites
    sites = []
    power_types = ["GRID"] * 30 + ["GRID_GEN"] * 18 + ["SOLAR_HYBRID"] * 12
    rng.shuffle(power_types)
    for i in range(1, 61):
        sid = f"S{i:03d}"
        sites.append({"site_id": sid, "site_name": f"{rng.choice(DISTRICTS)[:3].upper()}-{i:03d}",
                      "district": DISTRICTS[(i - 1) % len(DISTRICTS)],
                      "power_type": power_types[i - 1], "has_3g": rng.random() < 0.7})
    by_type = {pt: [s["site_id"] for s in sites if s["power_type"] == pt] for pt in set(power_types)}
    gen_sites = by_type["GRID_GEN"]
    grid_sites = by_type["GRID"]

    # Scenario sites (fixed, so the story in the README stays stable)
    A = gen_sites[0]          # power outage after the generator ran dry
    B = grid_sites[0]         # power outage with a short flap (merged)
    C = grid_sites[1]         # transmission outage + duplicate raise
    Dm = grid_sites[2]        # transmission outage crossing local midnight
    E = grid_sites[3]         # equipment outage with unrelated high temperature
    F = gen_sites[1]          # earlier mains failure already cleared -> equipment
    G = grid_sites[4]         # flapping with a 7 minute gap -> two outages
    Hs = grid_sites[5]        # uncleared power outage at end of day
    I_ = grid_sites[6]        # outage after the report day (local)
    J = grid_sites[7]         # outage just after local midnight (UTC previous day)
    K = gen_sites[2]          # mains + link both active -> power wins
    L = grid_sites[8]         # orphan clears from before the export window
    scenario_sites = {A, B, C, Dm, E, F, G, Hs, I_, J, K, L}  # P and the evening site are generator sites

    pool = [s["site_id"] for s in sites if s["site_id"] not in scenario_sites]
    clock_sites = sorted(rng.sample(pool, 5))          # NEs reporting Kigali time until fixed
    pool = [p for p in pool if p not in clock_sites]
    disc = rng.sample(pool, 3)                           # NE disconnected (PM not collected)

    # Expert-tier clusters: several GRID sites of one district (chosen
    # deterministically, no random draw) for the major-incident scenarios.
    site_info = {s["site_id"]: s for s in sites}
    free = [p for p in pool if p not in disc and site_info[p]["power_type"] in ("GRID", "SOLAR_HYBRID")]
    by_district = {}
    for p in sorted(free):
        by_district.setdefault(site_info[p]["district"], []).append(p)
    order = [dname for dname in DISTRICTS if len(by_district.get(dname, [])) >= 3]
    x_d = next(dname for dname in order if len(by_district[dname]) >= 4)
    rest = [dname for dname in order if dname != x_d]
    y_d, z_d = rest[0], rest[1]
    X = by_district[x_d][:4]
    Y = by_district[y_d][:3]
    Z = by_district[z_d][:3]
    cluster_sites = set(X + Y + Z)
    pool = [p for p in pool if p not in cluster_sites]
    disc_windows = {
        disc[0]: (T(2026, 10, 27, 3, 0), T(2026, 10, 27, 6, 30)),
        disc[1]: (T(2026, 10, 26, 20, 0), T(2026, 10, 27, 1, 15)),
        disc[2]: (T(2026, 10, 27, 18, 30), T(2026, 10, 27, 21, 0)),
    }

    # ------------------------------------------------------------------ cells
    cells = []
    for s in sites:
        techs = ["2G"] + (["3G"] if s["has_3g"] else []) + ["4G"]
        for tech in techs:
            for sector in (1, 2, 3):
                cells.append({"cell_id": f"{s['site_id']}-{tech}-{sector}", "site_id": s["site_id"],
                              "technology": tech, "sector": sector})
    voice_cells = [c for c in cells if c["technology"] in ("2G", "3G")]
    bad_drop = set(c["cell_id"] for c in rng.sample(voice_cells, 10))
    low_traffic = set(c["cell_id"] for c in rng.sample(voice_cells, 25))
    # make a few bad cells low-traffic: they top the ranking only if the threshold is ignored
    for c in rng.sample(sorted(bad_drop), 4):
        low_traffic.add(c)
    for c in cells:
        if c["technology"] == "4G":
            c["data_base"] = rng.uniform(200, 1500)
        else:
            c["data_base"] = rng.uniform(2, 10) if c["technology"] == "2G" else rng.uniform(30, 150)
        c["voice_base"] = rng.uniform(1.5, 4) if c["cell_id"] in low_traffic else rng.uniform(12, 60)
        c["fail_p"] = rng.uniform(0.005, 0.025)
        c["drop_p"] = rng.uniform(0.03, 0.07) if c["cell_id"] in bad_drop else rng.uniform(0.003, 0.015)

    # ------------------------------------------------------------------ alarms
    inst = []  # (site, alarm, start, end or None)

    def add(site, name, start, end):
        inst.append([site, name, start, end])

    d = lambda h, m=0, day=27: T(2026, 10, day, h, m)  # noqa: E731
    # A: mains fails, generator runs out of fuel, battery drains, site goes down
    add(A, "MAINS FAILURE", d(2, 10), d(9, 40))
    add(A, "GENERATOR RUNNING", d(2, 12), d(6, 30))
    add(A, "BATTERY LOW VOLTAGE", d(7, 50), d(9, 45))
    add(A, "SITE DOWN", d(8, 35), d(9, 52))
    # B: mains failure, battery low, site down with a 2 minute flap
    add(B, "MAINS FAILURE", d(11, 5), d(17, 20))
    add(B, "BATTERY LOW VOLTAGE", d(14, 30), d(17, 25))
    add(B, "SITE DOWN", d(15, 40), d(15, 43))
    add(B, "SITE DOWN", d(15, 45), d(17, 31))
    # C: transmission
    add(C, "LINK DOWN", d(4, 20), d(5, 55))
    add(C, "SITE DOWN", d(4, 21), d(5, 56))
    # Dm: transmission outage that starts before local midnight
    add(Dm, "LINK DOWN", d(21, 10, 26), d(23, 40, 26))
    add(Dm, "SITE DOWN", d(21, 11, 26), d(23, 41, 26))
    # E: equipment, with an unrelated high temperature alarm
    add(E, "HIGH TEMPERATURE", d(11, 20), d(13, 30))
    add(E, "SITE DOWN", d(12, 0), d(12, 47))
    # F: short mains failure, battery held; later equipment outage
    add(F, "MAINS FAILURE", d(5, 0), d(5, 40))
    add(F, "GENERATOR RUNNING", d(5, 2), d(5, 41))
    add(F, "SITE DOWN", d(6, 10), d(7, 5))
    # G: link down, site flaps with a 7 minute gap (two outages)
    add(G, "LINK DOWN", d(13, 0), d(14, 20))
    add(G, "SITE DOWN", d(13, 2), d(13, 20))
    add(G, "SITE DOWN", d(13, 27), d(14, 21))
    # Hs: mains failure never cleared, site down still active at export end
    add(Hs, "MAINS FAILURE", d(19, 30), None)
    add(Hs, "BATTERY LOW VOLTAGE", d(20, 50), None)
    add(Hs, "SITE DOWN", d(21, 15), None)
    # I_: outage on the next local day (still 27 Oct in UTC)
    add(I_, "SITE DOWN", d(22, 30), d(23, 10))
    # J: outage just after local midnight (26 Oct in UTC)
    add(J, "SITE DOWN", d(22, 20, 26), d(23, 0, 26))
    # K: mains failure takes down the microwave too; power is the root cause
    add(K, "MAINS FAILURE", d(16, 0), d(18, 0))
    add(K, "GENERATOR RUNNING", d(16, 3), d(16, 40))
    add(K, "LINK DOWN", d(16, 50), d(18, 5))
    add(K, "SITE DOWN", d(16, 52), d(18, 6))

    # P: grid lost in the evening, generator started twice and stopped, batteries
    # carried the site after midnight until it went down
    P = gen_sites[6]
    add(P, "MAINS FAILURE", d(20, 0, 26), d(3, 10))
    add(P, "GENERATOR RUNNING", d(20, 2, 26), d(21, 30, 26))
    add(P, "GENERATOR RUNNING", d(23, 0, 26), d(23, 45, 26))
    add(P, "BATTERY LOW VOLTAGE", d(0, 40), d(3, 15))
    add(P, "SITE DOWN", d(1, 30), d(3, 20))

    # evening grid cut on a generator site: generator runs across local midnight
    add(gen_sites[5], "MAINS FAILURE", d(21, 15), d(22, 35))
    add(gen_sites[5], "GENERATOR RUNNING", d(21, 17), d(22, 40))

    # X: fiber cut in one district. Three sites lose transmission within
    # minutes, a fourth (equipment fault) goes down at the exact second the
    # second site recovers. One site flaps for 2 minutes.
    x1, x2, x3, x4 = X
    s_ = dt.timedelta(seconds=1)
    add(x1, "LINK DOWN", d(9, 10), d(11, 40))
    add(x1, "SITE DOWN", d(9, 10) + 30 * s_, d(11, 41))
    add(x2, "LINK DOWN", d(9, 11), d(10, 30))
    add(x2, "SITE DOWN", d(9, 12), d(10, 30) + 30 * s_)
    add(x3, "LINK DOWN", d(9, 13), d(12, 5))
    add(x3, "SITE DOWN", d(9, 14), d(9, 50))
    add(x3, "SITE DOWN", d(9, 52), d(12, 6))
    add(x4, "SITE DOWN", d(10, 30) + 30 * s_, d(10, 58))
    # later the same day: two sites of the district down together (no incident);
    # x2's equipment outage lasts longer than its morning transmission outage
    add(x1, "SITE DOWN", d(15, 0), d(15, 30))
    add(x2, "SITE DOWN", d(15, 10), d(16, 40))

    # Y: regional grid cut late in the evening (local 23:00 onwards); the
    # batteries run out and three sites go down around local midnight.
    for site, down_at, up_at in ((Y[0], d(21, 40), d(22, 25)),
                                 (Y[1], d(21, 42), d(22, 10)),
                                 (Y[2], d(21, 45), d(22, 30))):
        add(site, "MAINS FAILURE", d(21, 0), d(23, 30))
        add(site, "BATTERY LOW VOLTAGE", d(21, 30), d(23, 35))
        add(site, "SITE DOWN", down_at, up_at)

    # Z: three sites down together just after local midnight of the next day
    # (still 27 Oct in UTC): not part of the report day.
    add(Z[0], "SITE DOWN", d(22, 15), d(22, 50))
    add(Z[1], "SITE DOWN", d(22, 16), d(22, 55))
    add(Z[2], "SITE DOWN", d(22, 18), d(22, 45))

    # background noise
    for s in gen_sites[7:]:
        if rng.random() < 0.6:
            st = WIN_START + dt.timedelta(minutes=rng.randint(30, 33 * 60))
            add(s, "GENERATOR RUNNING", st, st + dt.timedelta(minutes=rng.randint(20, 120)))
    for s in rng.sample(pool, 8):
        st = WIN_START + dt.timedelta(minutes=rng.randint(30, 33 * 60))
        add(s, rng.choice(["HIGH TEMPERATURE", "RECTIFIER FAULT"]), st,
            st + dt.timedelta(minutes=rng.randint(5, 90)))
    for s, (w0, w1) in disc_windows.items():
        add(s, "NE DISCONNECTED", w0, w1)

    events = []
    for site, name, start, end in inst:
        events.append([site, name, "RAISE", start])
        if end is not None:
            events.append([site, name, "CLEAR", end])
    # duplicate raise re-sent while active
    events.append([C, "SITE DOWN", "RAISE", d(5, 0)])
    events.append([A, "MAINS FAILURE", "RAISE", d(3, 15)])
    # orphan clears: alarms raised before the export window
    events.append([L, "LINK DOWN", "CLEAR", T(2026, 10, 26, 16, 30)])
    events.append([L, "SITE DOWN", "CLEAR", T(2026, 10, 26, 16, 41)])

    ev_rows = []
    for site, name, etype, t in events:
        rec = t + dt.timedelta(seconds=rng.randint(2, 120))
        if rng.random() < 0.12:
            rec += dt.timedelta(minutes=rng.randint(30, 90))   # late delivery
        ev_rows.append([site, name, etype, t, rec])
    ev_rows.sort(key=lambda r: (r[4], r[0], r[1], r[2]))       # ids follow arrival order
    alarm_out = [[f"E{i:05d}", r[0], r[1], r[2], ts(r[3]), ts(r[4])] for i, r in enumerate(ev_rows, 1)]

    # site down intervals for PM consistency
    down = {}
    for site, name, start, end in inst:
        if name == "SITE DOWN":
            down.setdefault(site, []).append((start, end or WIN_END + H))

    # ------------------------------------------------------------------ PM counters
    pm = []
    t = WIN_START
    rops = []
    while t < WIN_END:
        rops.append(t)
        t += ROP
    for c in cells:
        sid = c["site_id"]
        for r0 in rops:
            r1 = r0 + ROP
            if sid in disc_windows and disc_windows[sid][0] <= r0 < disc_windows[sid][1]:
                continue                                     # NE disconnected: no file
            if any(a <= r0 and r1 <= b for a, b in down.get(sid, [])):
                continue                                     # site down for the whole period: no file
            if rng.random() < 0.015:
                continue                                     # random collection failure
            unavail = sum(overlap(r0, r1, a, b) for a, b in down.get(sid, []))
            if unavail == 0 and rng.random() < 0.004:
                unavail = rng.randint(60, 900)               # short cell-level outage
            unavail = int(min(900, unavail))
            frac = (900 - unavail) / 900
            hour = (r0 + 2 * H).hour
            f = PROFILE[hour] * rng.uniform(0.85, 1.15) * frac
            if c["technology"] == "4G":
                att = succ = drops = None
            else:
                att = int(round(c["voice_base"] * f))
                fails = int(att * c["fail_p"] + rng.random())
                succ = att - fails
                drops = int(succ * c["drop_p"] + rng.random())
            data_mb = round(c["data_base"] * f, 2)
            collected = r1 + dt.timedelta(seconds=rng.randint(60, 600))
            if sid in clock_sites and collected < CLOCK_FIX:
                ne_start = r0 + 2 * H                        # NE clock on Kigali time
            else:
                ne_start = r0
            row = [c["cell_id"], ts(ne_start), ts(collected), att, succ, drops, f"{data_mb:.2f}", unavail]
            if sid not in clock_sites and rng.random() < 0.02:
                # first file was truncated; re-collected later with full counters
                k = rng.uniform(0.5, 0.85)
                trunc = [c["cell_id"], ts(ne_start), ts(collected),
                         None if att is None else int(att * k),
                         None if succ is None else int(succ * k),
                         None if drops is None else int(drops * k),
                         f"{data_mb * k:.2f}", unavail]
                row[2] = ts(collected + dt.timedelta(minutes=rng.randint(60, 300)))
                pm.append(trunc)
            pm.append(row)
    rng.shuffle(pm)

    # ------------------------------------------------------------------ generator meters
    runs = {s: [] for s in gen_sites}
    for site, name, start, end in inst:
        if name == "GENERATOR RUNNING" and site in runs:
            runs[site].append((start, end or WIN_END))
    resets = {gen_sites[0]: T(2026, 10, 27, 4, 20), gen_sites[3]: T(2026, 10, 27, 11, 40)}
    # make sure the reset sites run before and after their reset
    runs[gen_sites[3]] += [(T(2026, 10, 27, 7, 0), T(2026, 10, 27, 10, 30)),
                           (T(2026, 10, 27, 12, 10), T(2026, 10, 27, 15, 50))]
    # one generator running across local midnight
    runs[gen_sites[4]].append((T(2026, 10, 26, 20, 30), T(2026, 10, 26, 23, 45)))
    gen_rows = []
    for s in gen_sites:
        meter0 = round(rng.uniform(1200, 8000), 2)
        t = WIN_START
        while t <= WIN_END:
            reset_at = resets.get(s)
            if reset_at and t >= reset_at:
                hours = sum(overlap(reset_at, t, a, b) for a, b in runs[s]) / 3600
                value = hours
            else:
                hours = sum(overlap(WIN_START, t, a, b) for a, b in runs[s]) / 3600
                value = meter0 + hours
            boundary = t in (D_START, D_END)
            if boundary or rng.random() > 0.06:
                gen_rows.append([s, ts(t), f"{value:.2f}"])
                if rng.random() < 0.03:
                    gen_rows.append([s, ts(t), f"{value:.2f}"])   # polled twice
            t += H
    rng.shuffle(gen_rows)

    # ------------------------------------------------------------------ write
    def write(name, header, rows):
        with open(OUT / name, "w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(header)
            for r in rows:
                w.writerow(["" if v is None else v for v in r])

    write("sites.csv", ["site_id", "site_name", "district", "power_type"],
          [[s["site_id"], s["site_name"], s["district"], s["power_type"]] for s in sites])
    write("cells.csv", ["cell_id", "site_id", "technology", "sector"],
          [[c["cell_id"], c["site_id"], c["technology"], c["sector"]] for c in cells])
    clock_rows = []
    for s in sites:
        if s["site_id"] in clock_sites:
            clock_rows.append([s["site_id"], "LOCAL", "2026-01-01 00:00:00", ts(CLOCK_FIX)])
            clock_rows.append([s["site_id"], "UTC", ts(CLOCK_FIX), ""])
        else:
            clock_rows.append([s["site_id"], "UTC", "2025-01-01 00:00:00", ""])
    write("ne_clock_config.csv", ["site_id", "clock_mode", "valid_from_utc", "valid_to_utc"], clock_rows)
    write("pm_cell_15min.csv",
          ["cell_id", "ne_period_start", "collected_at_utc", "call_attempts", "call_setup_success",
           "call_drops", "data_volume_mb", "unavailable_seconds"], pm)
    write("alarm_events.csv",
          ["event_id", "site_id", "alarm_name", "event_type", "event_ts_utc", "received_at_utc"], alarm_out)
    write("alarm_correlation.csv", ["child_alarm", "parent_alarm"], [
        ["BATTERY LOW VOLTAGE", "MAINS FAILURE"],
        ["BATTERY LOW VOLTAGE", "RECTIFIER FAULT"],
        ["LINK DOWN", "MAINS FAILURE"],
        ["LINK DOWN", "BATTERY LOW VOLTAGE"],
        ["SITE DOWN", "MAINS FAILURE"],
        ["SITE DOWN", "BATTERY LOW VOLTAGE"],
        ["SITE DOWN", "RECTIFIER FAULT"],
        ["SITE DOWN", "LINK DOWN"],
        ["NE DISCONNECTED", "LINK DOWN"],
        ["NE DISCONNECTED", "SITE DOWN"],
    ])
    write("genset_readings.csv", ["site_id", "reading_ts_utc", "run_hours_meter"], gen_rows)

    print(f"sites {len(sites)}, cells {len(cells)}, pm rows {len(pm)}, alarm events {len(alarm_out)}, "
          f"genset readings {len(gen_rows)}")
    print(f"clock-misconfigured sites: {clock_sites}")
    print(f"fiber cut {x_d}: {X}; power cut {y_d}: {Y}; next-day cluster {z_d}: {Z}")


if __name__ == "__main__":
    main()

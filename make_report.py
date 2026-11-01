"""Build one HTML page that compares models across runs (no API calls).

  python make_report.py                                   # every results/final_* run
  python make_report.py results/final_gemma results/final_gpt55
  python make_report.py results/*  -o results/report_all.html

Open the HTML file in any browser. It works offline (one file, no internet).

The page has:
  1. Leaderboard: pass rate, first-try pass rate, pass@k, pass^k, partial credit, cost.
  2. Pass rate by difficulty tier.
  3. Task x model grid: passes / trials per cell, click a cell to jump to its details.
  4. Task details: the task request, then every trial of every model with its
     score, the grader's error or mismatched rows, and the final SQL.

It reads the saved transcripts, so it shows exactly what run_eval.py graded.
API errors are excluded from scores, as in summary.md.
"""
import argparse
import html
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TIERS = ["warm-up", "easy", "medium", "hard", "expert"]


def esc(v):
    return html.escape("" if v is None else str(v))


def pct(v):
    return "n/a" if v is None else f"{v:.0%}"


def num(v):
    return "n/a" if v is None else f"{v:.2f}"


def load_runs(run_dirs):
    """Return (records, runs). A model that appears in several runs is labelled
    'model @ run' so the runs are never mixed."""
    runs, raw = [], []
    for d in run_dirs:
        d = Path(d)
        files = sorted(d.glob("transcripts/*/*/trial_*.json"))
        if not files:
            continue
        meta = {}
        if (d / "summary.json").exists():
            meta = json.loads((d / "summary.json").read_text())
        runs.append({"run_id": d.name, "fingerprint": meta.get("fingerprint", "unknown"),
                     "guide": meta.get("guide", "unknown"), "trials": meta.get("trials_per_task")})
        for f in files:
            rec = json.loads(f.read_text())
            rec["_run"] = d.name
            raw.append(rec)
    runs_of_model = defaultdict(set)
    for r in raw:
        runs_of_model[r["model"]].add(r["_run"])
    for r in raw:
        r["_label"] = r["model"] if len(runs_of_model[r["model"]]) == 1 else f"{r['model']} @ {r['_run']}"
    return raw, runs


def load_task_meta():
    meta = {}
    for d in sorted((ROOT / "tasks").iterdir()):
        if (d / "task.json").exists():
            t = json.loads((d / "task.json").read_text())
            t["instruction"] = (d / "instruction.md").read_text() if (d / "instruction.md").exists() else ""
            meta[t["id"]] = t
    return meta


def stats(trials):
    graded = [t for t in trials if not t.get("api_error")]
    k = len(graded)
    p = sum(1 for t in graded if t.get("passed"))
    return {
        "graded": k, "passes": p,
        "pass_rate": p / k if k else None,
        "first_try": sum(1 for t in graded if t.get("first_attempt_passed", t.get("passed"))) / k if k else None,
        "mean_score": sum(float(t.get("score") or 0) for t in graded) / k if k else None,
        "api_errors": sum(1 for t in trials if t.get("api_error")),
        "cost": sum(float((t.get("response") or {}).get("cost_usd") or 0) for t in trials),
        "cutoff": sum(int(t.get("truncated_attempts") or 0) for t in trials),
    }


def cell_class(s):
    if not s["graded"]:
        return "na"
    if s["passes"] == s["graded"]:
        return "ok"
    return "some" if s["passes"] else "bad"


def anchor(task, label):
    return "d-" + re.sub(r"[^A-Za-z0-9]+", "-", f"{task}-{label}").strip("-")


CSS = """
:root{--bg:#f7f7f5;--panel:#fff;--ink:#1d1d1b;--muted:#6b6b66;--line:#e2e1dc;
--ok:#1f7a4d;--ok-bg:#dcf1e5;--some:#8a5a00;--some-bg:#fbecc7;--bad:#a8322a;--bad-bg:#f8dcd8;
--na-bg:#ecebe7;--accent:#2f5d8a;--code:#f1f0ec}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#151513;--panel:#1e1e1c;--ink:#ecebe6;
--muted:#a3a29b;--line:#34332f;--ok:#6fd39c;--ok-bg:#183b29;--some:#f0c66b;--some-bg:#3d3216;--bad:#f19a90;
--bad-bg:#43211d;--na-bg:#2a2a27;--accent:#8db8e3;--code:#262623}}
:root[data-theme="dark"]{--bg:#151513;--panel:#1e1e1c;--ink:#ecebe6;--muted:#a3a29b;--line:#34332f;--ok:#6fd39c;
--ok-bg:#183b29;--some:#f0c66b;--some-bg:#3d3216;--bad:#f19a90;--bad-bg:#43211d;--na-bg:#2a2a27;--accent:#8db8e3;--code:#262623}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:1200px;margin:0 auto;padding:28px 16px 80px}
h1{font-size:26px;margin:0 0 4px}h2{font-size:19px;margin:36px 0 10px}h3{font-size:16px;margin:0}
.muted{color:var(--muted)}.small{font-size:13px}
a{color:var(--accent)}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:16px;margin:12px 0}
.warn{background:var(--some-bg);color:var(--some);border-radius:8px;padding:10px 14px;margin:12px 0}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th,td{padding:7px 10px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
th{font-size:12px;text-transform:uppercase;letter-spacing:.03em;color:var(--muted);font-weight:600}
th:first-child,td:first-child{text-align:left}
.bar{display:inline-block;height:8px;border-radius:4px;background:var(--accent);vertical-align:middle;margin-left:8px}
.grid td{text-align:center;padding:4px}
.grid td:first-child{text-align:left;padding:7px 10px}
.cell{display:block;border-radius:6px;padding:6px 4px;text-decoration:none;font-weight:600;min-width:70px}
.cell small{display:block;font-weight:400;font-size:11px}
.ok{background:var(--ok-bg);color:var(--ok)}.some{background:var(--some-bg);color:var(--some)}
.bad{background:var(--bad-bg);color:var(--bad)}.na{background:var(--na-bg);color:var(--muted)}
.chip{display:inline-block;font-size:11px;padding:1px 7px;border-radius:10px;background:var(--na-bg);color:var(--muted);margin-left:6px;font-weight:600}
.badge{display:inline-block;font-size:12px;font-weight:700;padding:1px 8px;border-radius:5px;min-width:44px;text-align:center}
.model{border-top:1px solid var(--line);padding-top:12px;margin-top:12px}
.trial{margin:8px 0 8px 4px}
.trial ul{margin:6px 0 0;padding-left:20px;font-size:13px}
.trial li{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12px;word-break:break-word}
pre{background:var(--code);border-radius:8px;padding:12px;overflow-x:auto;font-size:12px;line-height:1.45;white-space:pre}
details>summary{cursor:pointer;color:var(--accent);font-size:13px;margin-top:6px}
.legend span{margin-right:12px}
.err{color:var(--bad);font-size:13px;word-break:break-word}
"""


def build(records, runs, tasks_meta, show_problems):
    labels = sorted({r["_label"] for r in records})
    task_ids = sorted({r["task"] for r in records})
    by = defaultdict(list)
    for r in records:
        by[(r["_label"], r["task"])].append(r)
    for v in by.values():
        v.sort(key=lambda r: r["trial"])

    # leaderboard
    board = []
    for m in labels:
        mine = [r for r in records if r["_label"] == m]
        s = stats(mine)
        per = [stats(by[(m, t)]) for t in task_ids]
        done = [p for p in per if p["graded"]]
        s["pass_at_k"] = sum(1 for p in done if p["passes"]) / len(done) if done else None
        s["pass_hat_k"] = sum(1 for p in done if p["passes"] == p["graded"]) / len(done) if done else None
        s["tasks"] = len(done)
        board.append((m, s))
    board.sort(key=lambda x: (-(x[1]["pass_rate"] or 0), -(x[1]["mean_score"] or 0)))
    order = [m for m, _ in board]

    out = [f"<!doctype html><html lang='en'><head><meta charset='utf-8'>"
           f"<meta name='viewport' content='width=device-width,initial-scale=1'>"
           f"<title>NOC Eval Results</title><style>{CSS}</style></head><body><main>"]
    out.append("<h1>NOC daily report eval: results</h1>")
    out.append("<p class='muted'>Inyenyeri Telecom (synthetic). Each model writes one DuckDB query per task; "
               "a deterministic grader compares it with the answer key. API errors are excluded from scores.</p>")

    fps = {r["fingerprint"] for r in runs} - {"unknown"}
    guides = {r["guide"] for r in runs} - {"unknown"}
    unfinished = [r["run_id"] for r in runs if r["fingerprint"] == "unknown"]

    def unk(v):
        return "not finished yet" if v == "unknown" else esc(v)
    run_rows = "".join(f"<tr><td>{esc(r['run_id'])}</td><td>{unk(r['fingerprint'])}</td>"
                       f"<td>{unk(r['guide'])}</td><td>{esc(r['trials'] or '')}</td></tr>" for r in runs)
    out.append("<div class='panel scroll'><table><tr><th>Run</th><th>Eval fingerprint</th><th>Data guide</th>"
               f"<th>Trials per task</th></tr>{run_rows}</table></div>")
    if len(fps) > 1:
        out.append("<div class='warn'>These runs have different eval fingerprints: the data, guide or "
                   "tasks changed between them, so their scores are not directly comparable.</div>")
    if unfinished:
        out.append("<div class='warn'>Not finished yet (no summary written): " + esc(", ".join(unfinished))
                   + ". Their numbers are partial; finish them with run_eval.py --resume.</div>")
    if len(guides) > 1:
        out.append("<div class='warn'>These runs used different data guides (definitions vs with_warnings).</div>")

    # 1. leaderboard
    out.append("<h2>1. Leaderboard</h2><div class='panel scroll'><table><tr><th>Model</th><th>Pass rate</th>"
               "<th>First try</th><th>pass@k</th><th>pass^k</th><th>Partial credit</th><th>Graded trials</th>"
               "<th>Cost (USD)</th><th>API errors</th><th>Cut-off</th></tr>")
    for m, s in board:
        w = int(round((s["pass_rate"] or 0) * 80))
        out.append(f"<tr><td>{esc(m)}</td><td>{pct(s['pass_rate'])}<span class='bar' style='width:{w}px'></span></td>"
                   f"<td>{pct(s['first_try'])}</td><td>{pct(s['pass_at_k'])}</td><td>{pct(s['pass_hat_k'])}</td>"
                   f"<td>{num(s['mean_score'])}</td>"
                   f"<td>{s['graded']}</td><td>{s['cost']:.2f}</td><td>{s['api_errors']}</td><td>{s['cutoff']}</td></tr>")
    out.append("</table><p class='small muted'>Pass rate: share of graded trials that matched the answer key "
               "exactly. First try: passed without any repair. pass@k: share of tasks passed in at least one "
               "trial. pass^k: share of tasks passed in every trial (reliability). Partial credit: mean share "
               "of correct rows. Cut-off: answers cut by the output token limit.</p></div>")

    # 2. tiers
    used = {tasks_meta.get(x, {}).get("difficulty") for x in task_ids} - {None}
    tiers_present = [t for t in TIERS if t in used] + sorted(used - set(TIERS))
    if tiers_present:
        out.append("<h2>2. Pass rate by difficulty</h2><div class='panel scroll'><table><tr><th>Model</th>")
        for t in tiers_present:
            n = sum(1 for x in task_ids if tasks_meta.get(x, {}).get("difficulty") == t)
            out.append(f"<th>{esc(t)} ({n} tasks)</th>")
        out.append("</tr>")
        for m in order:
            out.append(f"<tr><td>{esc(m)}</td>")
            for t in tiers_present:
                trials = [r for x in task_ids if tasks_meta.get(x, {}).get("difficulty") == t for r in by[(m, x)]]
                s = stats(trials)
                out.append(f"<td>{pct(s['pass_rate'])}</td>")
            out.append("</tr>")
        out.append("</table></div>")

    # 3. grid
    out.append("<h2>3. Task by model</h2><div class='panel scroll'><p class='small muted legend'>"
               "<span class='badge ok'>all</span> passed every trial "
               "<span class='badge some'>some</span> passed some trials "
               "<span class='badge bad'>none</span> passed no trial. "
               "Each cell shows passes / graded trials and the mean partial credit. Click a cell for details.</p>"
               "<table class='grid'><tr><th>Task</th>" + "".join(f"<th>{esc(m)}</th>" for m in order) + "</tr>")
    for t in task_ids:
        tm = tasks_meta.get(t, {})
        out.append(f"<tr><td><a href='#t-{esc(t)}'>{esc(t)}</a><span class='chip'>{esc(tm.get('difficulty', ''))}</span></td>")
        for m in order:
            s = stats(by[(m, t)])
            if not s["graded"] and not s["api_errors"]:
                out.append("<td><span class='cell na'>n/a</span></td>")
                continue
            txt = f"{s['passes']}/{s['graded']}" if s["graded"] else "API err"
            sub = f"{s['mean_score']:.2f}" if s["graded"] else ""
            out.append(f"<td><a class='cell {cell_class(s)}' href='#{anchor(t, m)}'>{txt}<small>{sub}</small></a></td>")
        out.append("</tr>")
    out.append("</table></div>")

    # 4. details
    out.append("<h2>4. Task details</h2>")
    for t in task_ids:
        tm = tasks_meta.get(t, {})
        out.append(f"<section class='panel' id='t-{esc(t)}'><h3>{esc(t)}: {esc(tm.get('title', ''))}"
                   f"<span class='chip'>{esc(tm.get('difficulty', ''))}</span></h3>")
        if tm.get("rules_tested"):
            out.append(f"<p class='small muted'>Rules tested: {esc(', '.join(tm['rules_tested']))}</p>")
        if tm.get("instruction"):
            out.append(f"<details><summary>Task request given to the model</summary><pre>{esc(tm['instruction'])}</pre></details>")
        for m in order:
            trials = by[(m, t)]
            if not trials:
                continue
            s = stats(trials)
            out.append(f"<div class='model' id='{anchor(t, m)}'><b>{esc(m)}</b> "
                       f"<span class='badge {cell_class(s)}'>{s['passes']}/{s['graded']}</span> "
                       f"<span class='small muted'>mean partial credit "
                       f"{'n/a' if s['mean_score'] is None else format(s['mean_score'], '.2f')}</span>")
            for r in trials:
                g = r.get("grade") or {}
                if r.get("api_error"):
                    cls, word = "na", "API ERROR"
                elif r.get("passed"):
                    cls, word = "ok", "PASS"
                else:
                    cls, word = "bad", "FAIL"
                extra = []
                if r.get("attempts_used", 1) > 1:
                    extra.append(f"{r['attempts_used']} attempts")
                if g.get("expected_rows") is not None:
                    extra.append(f"{g.get('returned_rows')} rows returned, {g.get('expected_rows')} expected")
                cost = float((r.get("response") or {}).get("cost_usd") or 0)
                if cost:
                    extra.append(f"${cost:.3f}")
                out.append(f"<div class='trial'><span class='badge {cls}'>{word}</span> trial {r['trial']}, "
                           f"score {float(r.get('score') or 0):.2f} <span class='small muted'>{esc(', '.join(extra))}</span>")
                err = r.get("api_error") or g.get("error")
                if err:
                    out.append(f"<div class='err'>{esc(str(err)[:400])}</div>")
                probs = g.get("problems") or []
                if probs and not r.get("passed"):
                    out.append("<ul>" + "".join(f"<li>{esc(p)}</li>" for p in probs[:show_problems]) + "</ul>")
                    if len(probs) > show_problems:
                        out.append(f"<div class='small muted'>and {len(probs) - show_problems} more</div>")
                if r.get("extracted_sql"):
                    out.append(f"<details><summary>Final SQL</summary><pre>{esc(r['extracted_sql'])}</pre></details>")
                out.append("</div>")
            out.append("</div>")
        out.append("</section>")
    out.append("<p class='small muted'>Generated by make_report.py from the saved transcripts.</p></main></body></html>")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs", nargs="*", help="run folders (default: every results/final_* folder)")
    ap.add_argument("-o", "--out", default=str(ROOT / "results" / "report.html"))
    ap.add_argument("--problems", type=int, default=8, help="mismatched rows to show per failed trial")
    args = ap.parse_args()
    dirs = args.runs or sorted(str(p) for p in (ROOT / "results").glob("final_*") if p.is_dir())
    if not dirs:
        raise SystemExit("no run folders given and no results/final_* found; pass folders, e.g. results/pilot_*")
    records, runs = load_runs(dirs)
    if not records:
        raise SystemExit("no transcripts found in: " + ", ".join(dirs))
    page = build(records, runs, load_task_meta(), args.problems)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    print(f"Wrote {out} ({len(records)} trials, {len(runs)} run(s)). Open it in your browser.")


if __name__ == "__main__":
    main()

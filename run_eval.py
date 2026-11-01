"""Harness: runs every task against one or more models, grades each trial,
saves full transcripts, and writes a summary table.

Examples:
  # free smoke test, no API key (answers with the reference solutions)
  python run_eval.py --models oracle --trials 1

  # how big is the prompt and how many calls would a run make?
  python run_eval.py --models openai/gpt-5-mini --trials 3 --estimate

  # open models through OpenRouter (export EVAL_API_KEY first)
  python run_eval.py --models qwen/<model-id> deepseek/<model-id> --trials 5

  # OpenRouter models with a hard spending cap (export EVAL_API_KEY first)
  python run_eval.py --models openai/gpt-5-mini --trials 3 --budget-usd 2

  # continue an interrupted run (re-runs only missing trials and API errors)
  python run_eval.py --models ... --trials 5 --run-id <same id> --resume

Outputs go to results/<run_id>/:
  prompts/<task>.txt                            exact prompt sent to every model
  transcripts/<model>/<task>/trial_<n>.json     prompt file, response, SQL, grade
  results.jsonl                                 one line per trial
  summary.md / summary.json                     pass rate, pass@k, pass^k, cost

API errors are never counted as model failures: they are reported separately
and re-run with --resume.
"""
import argparse
import concurrent.futures as cf
import datetime as dt
import json
import re
import sys
import threading
from collections import defaultdict
from pathlib import Path

import duckdb

from evalkit import grader, prompt
from evalkit.envfile import load_env
import os

from evalkit.client import ChatClient, provider_of, required_key

ROOT = Path(__file__).resolve().parent


def safe(name):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", name)


def load_tasks(selected):
    tasks = []
    for d in sorted((ROOT / "tasks").iterdir()):
        short = d.name.split("_")[0]          # "T05" selects T05_site_outages
        if (d / "task.json").exists() and (not selected or d.name in selected or short in selected):
            tasks.append(grader.load_task(d))
    return tasks


TRUNCATED = {"length", "max_tokens", "incomplete", "max_output_tokens"}

REPAIR_MSG = {
    "truncated": "Your previous answer was cut off by the output length limit before the final "
                 "query was complete. Return only the complete final query in a single ```sql code "
                 "block, with no further explanation.",
    "execution": "Running your query in DuckDB failed with this error:\n\n{error}\n\n"
                 "Fix the query. Return the complete corrected query in a single ```sql code block.",
    "no_sql": "I could not find a SQL query in a ```sql code block in your answer. "
              "Return the complete query in a single ```sql code block.",
}


def token_cost(usage, args):
    """Cost from token counts when the provider does not report a price."""
    if args.price_in is None or args.price_out is None or not usage:
        return 0.0
    tin = usage.get("prompt_tokens") or usage.get("input_tokens") or 0
    tout = usage.get("completion_tokens") or usage.get("output_tokens") or 0
    total = usage.get("total_tokens") or 0
    if total > tin + tout:
        # Gemini's OpenAI-compatible endpoint leaves the thinking tokens out of
        # completion_tokens but counts them in total_tokens; they are billed as
        # output, so count them as output.
        tout = total - tin
    return (tin * args.price_in + tout * args.price_out) / 1e6


def run_trial(client, model, spec, user_prompt, trial, args):
    """One trial. If the query cannot run (syntax or runtime error) or no query is
    found, the model sees ONLY that error message and may try again, up to
    --repair-attempts times. It never sees whether its result is correct."""
    conversation = [{"role": "user", "content": user_prompt}]
    attempts, api_error = [], None
    for attempt_no in range(1 + max(0, args.repair_attempts)):
        if model == "oracle":
            resp = {"content": f"```sql\n{spec['reference_sql']}\n```", "reasoning": None,
                    "finish_reason": "stop", "model_reported": "oracle", "usage": {},
                    "cost_usd": 0.0, "latency_s": 0}
        else:
            try:
                resp = client.chat(model, prompt.SYSTEM, conversation,
                                   temperature=args.temperature, max_tokens=args.max_tokens)
            except Exception as e:  # noqa: BLE001
                api_error = str(e)
                break
            if not resp.get("cost_usd") and provider_of(model) != "openrouter":
                resp["cost_usd"] = token_cost(resp.get("usage") or {}, args)
        truncated = str(resp.get("finish_reason") or "").lower() in TRUNCATED
        sql = prompt.extract_sql(resp.get("content", ""))
        grade = grader.grade(spec, sql)
        if truncated and not grade["passed"]:
            # The answer was cut off by our token limit: that is a harness limit,
            # not a wrong query. Do not show a misleading SQL error; ask for the
            # complete query instead.
            grade = dict(grade, error_kind="truncated",
                         error="answer cut off by the output token limit (" + str(grade.get("error", "")) + ")")
        attempts.append({"attempt": attempt_no + 1, "response": resp, "extracted_sql": sql,
                         "grade": grade, "truncated": truncated})
        kind = grade.get("error_kind")
        if kind not in REPAIR_MSG:
            break
        conversation += [{"role": "assistant", "content": resp.get("content", "")},
                         {"role": "user", "content": REPAIR_MSG[kind].format(error=grade.get("error", ""))}]

    if api_error and not attempts:
        final = {"response": {"content": "", "usage": {}, "cost_usd": 0.0}, "extracted_sql": "",
                 "grade": {"passed": False, "score": 0.0, "error": f"API error: {api_error}"}}
    else:
        final = attempts[-1]
        if api_error:
            # The model never got its chance to fix the query (server error on
            # the repair call). That is not a model failure: keep the trial as
            # an API error so --resume runs it again.
            final["grade"]["note"] = f"repair call failed: {api_error}"
            api_error = f"repair call failed: {api_error}"
    resp = dict(final["response"])
    resp["cost_usd"] = sum(float(a["response"].get("cost_usd") or 0) for a in attempts)
    grade = final["grade"]
    return {
        "model": model, "task": spec["id"], "trial": trial,
        "passed": grade["passed"], "score": grade["score"],
        "attempts_used": len(attempts),
        "first_attempt_passed": bool(attempts and attempts[0]["grade"]["passed"]),
        "truncated_attempts": sum(1 for a in attempts if a.get("truncated")),
        "grade": grade, "extracted_sql": final["extracted_sql"], "response": resp,
        "attempts": attempts, "api_error": api_error,
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    }


def pass_stats(trials):
    k = len(trials)
    passes = sum(t["passed"] for t in trials)
    return {"trials": k, "passes": passes, "pass_rate": passes / k if k else None,
            "pass_at_k": passes > 0 if k else None, "pass_hat_k": (passes == k) if k else None,
            "mean_score": sum(t["score"] for t in trials) / k if k else None}


def for_terminal(markdown):
    """Render the Markdown summary as aligned plain-text tables for the terminal.
    summary.md keeps the Markdown version (for GitHub and the README)."""
    out, block = [], []

    def flush():
        if not block:
            return
        rows = [[c.strip() for c in line.strip().strip("|").split("|")] for line in block
                if not set(line.replace("|", "").strip()) <= set("-: ")]
        widths = [max(len(r[i]) for r in rows if i < len(r)) for i in range(len(rows[0]))]
        for n, r in enumerate(rows):
            out.append("  ".join(cell.ljust(widths[i]) for i, cell in enumerate(r)).rstrip())
            if n == 0:
                out.append("  ".join("-" * w for w in widths))
        block.clear()

    for line in markdown.splitlines():
        if line.startswith("|"):
            block.append(line)
        else:
            flush()
            out.append(line.lstrip("# ").replace("`", ""))
    flush()
    return "\n".join(out)


GUIDES = {"definitions": "data_dictionary.md", "with_warnings": "data_dictionary_with_warnings.md"}


def fingerprint(guide):
    """Short hash of everything a model is evaluated on (data, guide, task
    requests and answer keys). Two runs with the same fingerprint are comparable."""
    import hashlib
    h = hashlib.sha256()
    files = sorted((ROOT / "data" / "generated").glob("*.csv")) + [ROOT / "docs" / GUIDES[guide]]
    files += sorted((ROOT / "tasks").glob("*/instruction.md")) + sorted((ROOT / "tasks").glob("*/reference.sql"))
    files += sorted((ROOT / "tasks").glob("*/task.json"))
    for f in files:
        h.update(f.relative_to(ROOT).as_posix().encode())
        h.update(f.read_bytes())
    return h.hexdigest()[:12]


def summarise(records, tasks, models, args, run_dir):
    graded = [r for r in records if not r["api_error"]]
    by = defaultdict(list)
    for r in graded:
        by[(r["model"], r["task"])].append(r)
    summary = {"run_id": run_dir.name, "trials_per_task": args.trials,
               "guide": getattr(args, "guide", "definitions"),
               "fingerprint": fingerprint(getattr(args, "guide", "definitions")),
               "repair_attempts": getattr(args, "repair_attempts", 0),
               "temperature": args.temperature, "max_tokens": args.max_tokens,
               "duckdb_version": duckdb.__version__, "models": {}}
    lines = [f"# Results: run `{run_dir.name}`", "",
             f"Data guide: {getattr(args, 'guide', 'definitions')}. "
             f"Eval fingerprint: {fingerprint(getattr(args, 'guide', 'definitions'))}. "
             f"Trials per task requested: {args.trials}. Temperature: "
             f"{args.temperature if args.temperature is not None else 'provider default'}. "
             f"Max output tokens: {args.max_tokens}. Repair attempts after a query fails to run: "
             f"{getattr(args, 'repair_attempts', 0)}. API errors are excluded from scores.", "",
             "| Model | Graded trials | Pass rate | First-try pass rate | pass@k (tasks) | pass^k (tasks) | Mean partial credit | Cost (USD) | API errors | Cut-off answers |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for m in models:
        per_task = {t["id"]: pass_stats(by[(m, t["id"])]) for t in tasks}
        mine = [r for r in graded if r["model"] == m]
        complete = [s for s in per_task.values() if s["trials"]]
        cost = sum(float(r["response"].get("cost_usd") or 0) for r in records if r["model"] == m)
        overall = {
            "graded_trials": len(mine),
            "pass_rate": sum(r["passed"] for r in mine) / len(mine) if mine else None,
            "first_try_pass_rate": (sum(r.get("first_attempt_passed", r["passed"]) for r in mine) / len(mine)
                                    if mine else None),
            "pass_at_k": sum(s["pass_at_k"] for s in complete) / len(complete) if complete else None,
            "pass_hat_k": sum(s["pass_hat_k"] for s in complete) / len(complete) if complete else None,
            "mean_score": sum(r["score"] for r in mine) / len(mine) if mine else None,
            "cost_usd": round(cost, 4),
            "api_errors": sum(1 for r in records if r["model"] == m and r["api_error"]),
            "truncated_attempts": sum(r.get("truncated_attempts", 0) for r in records if r["model"] == m),
        }
        summary["models"][m] = {"overall": overall, "per_task": per_task}
        fmt = lambda v, p=True: "n/a" if v is None else (f"{v:.0%}" if p else f"{v:.2f}")  # noqa: E731
        lines.append(f"| {m} | {overall['graded_trials']} | {fmt(overall['pass_rate'])} | {fmt(overall['first_try_pass_rate'])} | "
                     f"{fmt(overall['pass_at_k'])} | {fmt(overall['pass_hat_k'])} | "
                     f"{fmt(overall['mean_score'], False)} | {overall['cost_usd']:.2f} | "
                     f"{overall['api_errors']} | {overall['truncated_attempts']} |")
    lines += ["", "## Per task (passes / graded trials, mean partial credit)", "",
              "| Task | " + " | ".join(models) + " |",
              "|---|" + "---|" * len(models)]
    for t in tasks:
        cells = []
        for m in models:
            s = summary["models"][m]["per_task"][t["id"]]
            cells.append("n/a" if not s["trials"] else f"{s['passes']}/{s['trials']} ({s['mean_score']:.2f})")
        lines.append(f"| {t['id']} | " + " | ".join(cells) + " |")
    (run_dir / "summary.md").write_text("\n".join(lines) + "\n")
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument("--tasks", nargs="*", default=None, help="task ids or short ids like T05 (default: all)")
    ap.add_argument("--trials", type=int, default=5)
    ap.add_argument("--temperature", type=float, default=None)
    ap.add_argument("--max-tokens", type=int, default=32000,
                    help="output token limit per call; reasoning models need room to think")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--repair-attempts", type=int, default=2,
                    help="times a model may fix a query that fails to run (it only sees the error message)")
    ap.add_argument("--budget-usd", type=float, default=None,
                    help="stop starting new calls once this much has been spent in this run "
                         "(OpenRouter reports its price; for other providers also give --price-in/--price-out)")
    ap.add_argument("--price-in", type=float, default=None,
                    help="USD per 1M input tokens, to compute cost for providers that do not report it")
    ap.add_argument("--price-out", type=float, default=None,
                    help="USD per 1M output tokens (include reasoning tokens), same purpose")
    ap.add_argument("--guide", choices=sorted(GUIDES), default="definitions",
                    help="data guide given to the model: 'definitions' (default, the eval) or "
                         "'with_warnings' (older version that also points at every pitfall; for comparison)")
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--resume", action="store_true", help="keep finished trials of --run-id, redo the rest")
    ap.add_argument("--estimate", action="store_true", help="print prompt size and call count, then exit")
    ap.add_argument("--export-prompts", metavar="DIR", default=None,
                    help="write the prompts to DIR for manual testing in chat apps (see grade_manual.py), then exit")
    args = ap.parse_args()
    loaded = load_env(ROOT / ".env")
    if loaded:
        print("Loaded from .env: " + ", ".join(loaded))

    tasks = load_tasks(args.tasks)
    if not tasks:
        sys.exit("no tasks found")
    dictionary = (ROOT / "docs" / GUIDES[args.guide]).read_text()
    prompts = {t["id"]: prompt.build(t, dictionary) for t in tasks}

    if args.export_prompts:
        out = Path(args.export_prompts)
        out.mkdir(parents=True, exist_ok=True)
        for tid, p in prompts.items():
            (out / f"{tid}.txt").write_text(prompt.SYSTEM + "\n\n" + p)
        print(f"Wrote {len(prompts)} prompts to {out}/. Paste each one into a NEW chat, then save the full "
              "answer as manual_runs/<model-label>/<task_id>/trial_<n>.txt and run grade_manual.py.")
        return

    priced = args.price_in is not None and args.price_out is not None
    unpriced = [m for m in args.models if provider_of(m) in ("openai", "anthropic", "gemini", "deepseek", "kimi")]
    if args.budget_usd is not None and unpriced and not priced:
        sys.exit("--budget-usd cannot protect " + ", ".join(unpriced) + " because these providers do not "
                 "report a price. Add --price-in and --price-out (USD per 1M tokens, from the provider's "
                 "price page), or run them through OpenRouter instead.")
    if unpriced and not priced and not args.estimate:
        print("WARNING: no spending cap for " + ", ".join(unpriced) + ". Watch your provider's billing page, "
              "or add --budget-usd with --price-in/--price-out.")

    missing = sorted({required_key(m) for m in args.models if required_key(m) and not os.environ.get(required_key(m))})
    if missing and not args.estimate:
        sys.exit("Missing API key environment variable(s): " + ", ".join(missing)
                 + ". Set them first, for example: export " + missing[0] + "=\"your-key\"")

    jobs_all = [(m, t, n) for n in range(1, args.trials + 1) for t in tasks for m in args.models]
    if args.estimate:
        sizes = {tid: len(p) for tid, p in prompts.items()}
        avg = sum(sizes.values()) / len(sizes)
        print(f"Prompt size: {min(sizes.values())} to {max(sizes.values())} characters "
              f"(about {avg / 4:,.0f} input tokens each, rough estimate).")
        print(f"Calls: {len(jobs_all)} ({len(args.models)} models x {len(tasks)} tasks x {args.trials} trials).")
        print(f"Input tokens for the run: about {len(jobs_all) * avg / 4:,.0f}. Output tokens depend on the "
              "model (reasoning models write much more). Multiply by the model's price per token.")
        return

    run_id = args.run_id or dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = ROOT / "results" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "prompts").mkdir(exist_ok=True)
    for tid, p in prompts.items():
        (run_dir / "prompts" / f"{tid}.txt").write_text(p)

    records = []
    done = set()
    if args.resume:
        for f in (run_dir / "transcripts").glob("*/*/trial_*.json"):
            rec = json.loads(f.read_text())
            if not rec.get("api_error") and rec["model"] in args.models:
                records.append(rec)
                done.add((rec["model"], rec["task"], rec["trial"]))
    jobs = [(m, t, n) for m, t, n in jobs_all if (m, t["id"], n) not in done]

    client = ChatClient()
    print(f"Running {len(jobs)} trials ({len(done)} already done) -> {run_dir}")
    lock = threading.Lock()
    spent = {"usd": 0.0}
    out_jsonl = open(run_dir / "results.jsonl", "a")

    daily_hit = set()

    def job(m, t, n):
        if args.budget_usd is not None and spent["usd"] >= args.budget_usd:
            print(f"  budget reached, skipping {m} {t['id']} trial {n}")
            return
        if m in daily_hit:
            return  # daily limit reached for this model: --resume runs it after the reset
        rec = run_trial(client, m, t, prompts[t["id"]], n, args)
        path = run_dir / "transcripts" / safe(m) / t["id"]
        path.mkdir(parents=True, exist_ok=True)
        full = dict(rec, prompt_file=f"prompts/{t['id']}.txt")
        (path / f"trial_{n}.json").write_text(json.dumps(full, indent=2, default=str))
        slim = {k: rec.get(k) for k in ("model", "task", "trial", "passed", "score", "attempts_used",
                                        "first_attempt_passed", "api_error", "timestamp_utc")}
        slim["usage"] = rec["response"].get("usage")
        slim["cost_usd"] = rec["response"].get("cost_usd")
        slim["error"] = rec["grade"].get("error")
        with lock:
            spent["usd"] += float(rec["response"].get("cost_usd") or 0)
            records.append(rec)
            out_jsonl.write(json.dumps(slim, default=str) + "\n")
            out_jsonl.flush()
            mark = "API ERROR" if rec["api_error"] else ("PASS" if rec["passed"] else "fail")
            err = rec["api_error"] or rec["grade"].get("error")
            api_err = str(rec["api_error"] or "")
            if ("daily request limit" in api_err or "spending limit" in api_err) and m not in daily_hit:
                daily_hit.add(m)
                what = "SPENDING LIMIT" if "spending limit" in api_err else "DAILY LIMIT"
                print(f"  {what} reached for {m}: skipping its remaining trials. "
                      f"Fix it (or wait for the reset), then run the same command with --resume.")
            print(f"  {m:36s} {t['id']:26s} trial {n}: {mark:9s} score {rec['score']:.2f}"
                  f"  spent ${spent['usd']:.3f}{'  ' + err[:70] if err else ''}")

    with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
        list(ex.map(lambda j: job(*j), jobs))
    out_jsonl.close()
    print()
    print(for_terminal(summarise(records, tasks, args.models, args, run_dir)))
    print(f"\nSaved: {run_dir / 'summary.md'} (Markdown) and summary.json")


if __name__ == "__main__":
    main()

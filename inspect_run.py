"""Show why trials failed, from the saved transcripts (no API calls).

  python inspect_run.py results/final_gemma
  python inspect_run.py results/final_gemma --task T01 --problems 6
  python inspect_run.py results/final_gemma --task T01 --sql      # also print the final SQL

For every failed trial it prints the score, the grader's error (if the query
did not run) and the first rows that did not match the answer key.
"""
import argparse
import json
from pathlib import Path


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir")
    ap.add_argument("--task", default=None, help="task id or short id like T01")
    ap.add_argument("--problems", type=int, default=4, help="mismatched rows to show per trial")
    ap.add_argument("--sql", action="store_true", help="print the model's final SQL")
    args = ap.parse_args()

    files = sorted(Path(args.run_dir).glob("transcripts/*/*/trial_*.json"))
    if not files:
        raise SystemExit(f"no transcripts under {args.run_dir}")
    shown = 0
    for f in files:
        rec = json.loads(f.read_text())
        task = rec["task"]
        if args.task and not (task == args.task or task.split("_")[0] == args.task):
            continue
        if rec.get("passed") or rec.get("api_error"):
            continue
        g = rec.get("grade", {})
        print(f"== {rec['model']} | {task} | trial {rec['trial']} | score {rec.get('score')} "
              f"| attempts {rec.get('attempts_used', 1)}")
        if g.get("error"):
            print(f"   error: {g['error'][:300]}")
        for p in (g.get("problems") or [])[: args.problems]:
            print(f"   - {p}")
        if args.sql:
            print("   --- final SQL ---")
            print("\n".join("   " + line for line in (rec.get("extracted_sql") or "").splitlines()))
        shown += 1
    print(f"\n{shown} failed trial(s) shown.")


if __name__ == "__main__":
    main()

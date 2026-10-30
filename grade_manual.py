"""Grade answers collected by hand from chat apps (ChatGPT, Claude, Gemini,
Kimi, DeepSeek, ...), with the same grader and report format as run_eval.py.

Use this when you have a chat subscription but no API key for a model.

1. Export the prompts:
     python run_eval.py --models oracle --export-prompts manual_prompts
2. For each task, open a NEW chat (no memory, no custom instructions, no
   file uploads), paste the whole content of manual_prompts/<task_id>.txt and
   send it. Copy the model's FULL answer.
3. Save it as   manual_runs/<model-label>/<task_id>/trial_<n>.txt
   for example  manual_runs/chatgpt-app_gpt-5/T05_site_outages/trial_1.txt
   Use one new chat per trial. Put the model name and version shown in the app
   in the label, and note the date in manual_runs/<model-label>/NOTES.txt.
4. Grade everything:
     python grade_manual.py
   Results go to results/manual_<date>/ (summary.md, summary.json, transcripts).

Note for the README: chat apps can change silently and add their own system
prompt, so these results are less reproducible than API runs. Report them in a
separate table and keep the saved answers as transcripts.
"""
import argparse
import datetime as dt
import json
from pathlib import Path
from types import SimpleNamespace

from evalkit import grader, prompt
from run_eval import ROOT, for_terminal, load_tasks, safe, summarise


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", default="manual_runs", help="folder with <model>/<task>/trial_<n>.txt")
    ap.add_argument("--run-id", default=None)
    args = ap.parse_args()

    base = Path(args.dir)
    if not base.exists():
        raise SystemExit(f"{base}/ not found. See the instructions at the top of this file.")
    tasks = load_tasks(None)
    by_id = {t["id"]: t for t in tasks}
    run_dir = ROOT / "results" / (args.run_id or "manual_" + dt.datetime.now().strftime("%Y%m%d_%H%M%S"))
    records, models = [], []
    for model_dir in sorted(p for p in base.iterdir() if p.is_dir()):
        model = model_dir.name
        models.append(model)
        for task_dir in sorted(p for p in model_dir.iterdir() if p.is_dir()):
            spec = by_id.get(task_dir.name)
            if spec is None:
                print(f"  skipping unknown task folder {task_dir}")
                continue
            for f in sorted(task_dir.glob("trial_*.txt")):
                trial = int(f.stem.split("_")[1])
                answer = f.read_text()
                sql = prompt.extract_sql(answer)
                grade = grader.grade(spec, sql)
                rec = {"model": model, "task": spec["id"], "trial": trial,
                       "passed": grade["passed"], "score": grade["score"], "grade": grade,
                       "extracted_sql": sql,
                       "response": {"content": answer, "source": "manual chat app copy", "cost_usd": 0.0},
                       "api_error": None, "answer_file": str(f)}
                out = run_dir / "transcripts" / safe(model) / spec["id"]
                out.mkdir(parents=True, exist_ok=True)
                (out / f"trial_{trial}.json").write_text(json.dumps(rec, indent=2, default=str))
                records.append(rec)
                mark = "PASS" if grade["passed"] else "fail"
                err = grade.get("error")
                print(f"  {model:30s} {spec['id']:26s} trial {trial}: {mark:5s} score {grade['score']:.2f}"
                      f"{'  ' + err[:70] if err else ''}")
    if not records:
        raise SystemExit("no answers found")
    trials = max(r["trial"] for r in records)
    settings = SimpleNamespace(trials=trials, temperature=None, max_tokens=None)
    print()
    print(for_terminal(summarise(records, tasks, models, settings, run_dir)))


if __name__ == "__main__":
    main()

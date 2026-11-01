"""Grader validation ("oracle check").

For every task this script proves that:
  1. the reference solution PASSES the grader, and
  2. every deliberately wrong solution in tasks/<id>/wrong/ FAILS the grader,
  3. the reference result matches an independent pure-Python implementation
     (reference/python_reference.py) that does not use SQL at all.

Run it before any model run. Exit code is non-zero if anything is off.

Usage: python validate_graders.py
"""
import sys
from pathlib import Path

from evalkit import grader
from reference import python_reference

ROOT = Path(__file__).resolve().parent


def main():
    ok = True
    for task_dir in sorted((ROOT / "tasks").iterdir()):
        if not (task_dir / "task.json").exists():
            continue
        spec = grader.load_task(task_dir)
        ref = grader.grade(spec, spec["reference_sql"])
        status = "PASS" if ref["passed"] else "FAIL"
        print(f"\n{spec['id']}  reference -> {status} ({ref.get('expected_rows')} rows)")
        ok &= ref["passed"]

        # independent cross-check
        py_cols, py_rows = python_reference.solve(spec["id"])
        exp_cols, exp_rows = grader.expected(spec)
        cross = grader.compare(spec, exp_cols, exp_rows, py_cols, py_rows)
        print(f"  independent python implementation agrees: {cross['passed']}")
        if not cross["passed"]:
            print("   ", cross["problems"][:5])
        ok &= cross["passed"]

        # No false fails: equivalent answers written differently must pass.
        names = [c["name"] for c in spec["columns"]]
        body = spec["reference_sql"].strip().rstrip(";")
        variants = {
            "reordered columns + shuffled rows":
                f"SELECT {', '.join(reversed(names))} FROM ({body}) ORDER BY random()",
            "upper-case column aliases":
                f"SELECT {', '.join(f'{n} AS {n.upper()}' for n in names)} FROM ({body})",
            "trailing semicolon": body + ";",
        }
        def as_variant(c):
            n = c["name"]
            if c["kind"] == "string":
                return f"lower({n}) AS {n}"
            if c["kind"] == "timestamp":
                return f"CAST({n} AS TIMESTAMPTZ) AS {n}"
            if c["kind"] == "date":
                return f"strftime({n}, '%Y-%m-%d') AS {n}"
            return f"CAST({n} AS DECIMAL(18, 4)) AS {n}"
        variants["text lower-case, TIMESTAMPTZ, dates as text, DECIMAL"] = (
            f"SELECT {', '.join(as_variant(c) for c in spec['columns'])} FROM ({body})")
        for label, sql in variants.items():
            res = grader.grade(spec, sql)
            print(f"  equivalent: {label:38s} -> {'accepted' if res['passed'] else 'REJECTED (BAD)'}")
            ok &= res["passed"]

        for wrong in sorted((task_dir / "wrong").glob("*.sql")):
            res = grader.grade(spec, wrong.read_text())
            # a wrong solution must RUN and fail on its logic; a crash proves nothing
            caught = not res["passed"] and res.get("error_kind") != "execution"
            detail = res.get("error") or f"score {res['score']}, e.g. {res['problems'][:1]}"
            verdict = "rejected" if caught else ("CRASHED (BAD TEST)" if res.get("error_kind") == "execution" else "ACCEPTED (BAD)")
            print(f"  wrong/{wrong.name:32s} -> {verdict}  {detail}")
            ok &= caught
    # Sandbox: the model's SQL must not be able to read files, write, or escape.
    spec = grader.load_task(sorted(p for p in (ROOT / "tasks").iterdir() if p.is_dir())[0])
    attacks = {
        "read a file": "SELECT * FROM read_csv('data/generated/sites.csv')",
        "two statements": "SELECT 1; SELECT 2",
        "drop table": "DROP TABLE transactions",
        "change settings": "SET enable_external_access = true",
        "empty response": "",
    }
    print("\nSandbox checks")
    for label, sql in attacks.items():
        res = grader.grade(spec, sql)
        blocked = not res["passed"] and "error" in res
        print(f"  {label:20s} -> {'blocked' if blocked else 'NOT BLOCKED (BAD)'}  {res.get('error', '')[:80]}")
        ok &= blocked

    print("\nALL GRADER CHECKS PASSED" if ok else "\nGRADER VALIDATION FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()

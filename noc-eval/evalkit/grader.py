"""Code-based grader: executes a candidate SQL query and compares its result
table with the result of the task's reference solution.

Grading rules (identical for every task):
  * The candidate must be exactly one read-only SELECT statement.
  * Column names must match the task spec (case-insensitive, any order).
  * Rows are matched on the key columns; row order never matters.
  * Numbers are compared with the task's absolute tolerance; dates are
    normalised to ISO strings; strings are trimmed.
  * PASS only if every expected row is matched and there are no extra rows.
  * Partial credit = matched rows / max(expected rows, returned rows), so
    returning extra or duplicate rows lowers the score.
"""
import datetime as dt
import json
import threading
from pathlib import Path

import duckdb

from . import db

TIMEOUT_S = 60


class GradeError(Exception):
    pass


def load_task(task_dir):
    task_dir = Path(task_dir)
    spec = json.loads((task_dir / "task.json").read_text())
    spec["dir"] = task_dir
    spec["instruction"] = (task_dir / "instruction.md").read_text()
    spec["reference_sql"] = (task_dir / "reference.sql").read_text()
    return spec


def run_sql(sql, timeout=TIMEOUT_S):
    """Run one SELECT in a fresh sandboxed DB. Returns (columns, rows)."""
    con = db.connect()
    try:
        stmts = con.extract_statements(sql)
    except duckdb.Error as e:
        con.close()
        raise GradeError(f"SQL parse error: {e}")
    if len(stmts) != 1:
        con.close()
        raise GradeError(f"expected exactly 1 statement, got {len(stmts)}")
    if stmts[0].type != duckdb.StatementType.SELECT:
        con.close()
        raise GradeError(f"only SELECT is allowed, got {stmts[0].type}")

    result = {}

    def work():
        try:
            cur = con.execute(sql)
            result["cols"] = [d[0] for d in cur.description]
            result["rows"] = cur.fetchall()
        except Exception as e:  # noqa: BLE001
            result["err"] = e

    t = threading.Thread(target=work, daemon=True)
    t.start()
    t.join(timeout)
    if t.is_alive():
        con.interrupt()
        t.join(5)
        con.close()
        raise GradeError(f"query exceeded {timeout}s timeout")
    con.close()
    if "err" in result:
        raise GradeError(f"SQL execution error: {result['err']}")
    return result["cols"], result["rows"]


def _norm(value, kind):
    if value is None:
        return None
    if kind == "timestamp":
        if isinstance(value, dt.datetime):
            if value.tzinfo is not None:
                value = value.astimezone(dt.timezone.utc).replace(tzinfo=None)
            return value.replace(microsecond=0).isoformat(sep=" ")
        return str(value).strip().replace("T", " ")[:19]
    if kind == "date":
        if isinstance(value, dt.datetime):
            if value.tzinfo is not None:
                value = value.astimezone(dt.timezone.utc)
            return value.date().isoformat()
        if isinstance(value, dt.date):
            return value.isoformat()
        return str(value).strip()[:10]
    if kind == "number":
        try:
            return float(value)
        except (TypeError, ValueError):
            return str(value)
    return str(value).strip().casefold()   # text compared case-insensitively


def _to_records(cols, rows, spec):
    lower = [c.lower() for c in cols]
    want = [c["name"].lower() for c in spec["columns"]]
    missing = [w for w in want if w not in lower]
    extra = [c for c in lower if c not in want]
    if missing or extra:
        raise GradeError(f"column mismatch: missing={missing} extra={extra} (got {cols})")
    idx = {c: lower.index(c) for c in want}
    kinds = {c["name"].lower(): c["kind"] for c in spec["columns"]}
    return [{c: _norm(r[idx[c]], kinds[c]) for c in want} for r in rows]


def _key(rec, spec):
    parts = []
    for c in spec["columns"]:
        if c.get("key"):
            v = rec[c["name"].lower()]
            if c["kind"] == "number" and isinstance(v, float):
                v = round(v, 6)
            parts.append(v)
    return tuple(parts)


def _values_match(exp, got, spec):
    diffs = []
    for c in spec["columns"]:
        if c.get("key"):
            continue
        n = c["name"].lower()
        e, g = exp[n], got[n]
        if c["kind"] == "number" and isinstance(e, float) and isinstance(g, float):
            if abs(e - g) > c.get("tol", 0) + 1e-9:
                diffs.append(f"{n}: expected {e} got {g}")
        elif e != g:
            diffs.append(f"{n}: expected {e!r} got {g!r}")
    return diffs


def compare(spec, exp_cols, exp_rows, got_cols, got_rows):
    exp = _to_records(exp_cols, exp_rows, spec)
    got = _to_records(got_cols, got_rows, spec)
    exp_by_key = {}
    for r in exp:
        exp_by_key[_key(r, spec)] = r
    if len(exp_by_key) != len(exp):
        raise GradeError("reference result has duplicate keys (task bug)")
    got_by_key = {}
    dup_keys = 0
    for r in got:
        k = _key(r, spec)
        if k in got_by_key:
            dup_keys += 1
        got_by_key[k] = r
    matched, problems = 0, []
    for k, e in exp_by_key.items():
        g = got_by_key.get(k)
        if g is None:
            problems.append(f"missing row {k}")
            continue
        d = _values_match(e, g, spec)
        if d:
            problems.append(f"row {k}: " + "; ".join(d))
        else:
            matched += 1
    extra = [k for k in got_by_key if k not in exp_by_key]
    for k in extra:
        problems.append(f"unexpected row {k}")
    if dup_keys:
        problems.append(f"{dup_keys} duplicate key rows returned")
    denom = max(len(exp), len(got)) or 1
    score = matched / denom
    passed = matched == len(exp) and len(got) == len(exp) and not extra and not dup_keys
    return {"passed": passed, "score": round(score, 4), "matched": matched,
            "expected_rows": len(exp), "returned_rows": len(got), "problems": problems}


_expected_cache = {}


def expected(spec):
    key = spec["id"]
    if key not in _expected_cache:
        _expected_cache[key] = run_sql(spec["reference_sql"])
    return _expected_cache[key]


def grade(spec, candidate_sql):
    """Grade a candidate. Never raises; failures are reported in the result.

    error_kind tells the harness what went wrong:
      no_sql     no query found in the answer
      execution  the query could not run (parse error, not a SELECT, runtime
                 error, timeout). Only these two kinds may be shown back to the
                 model, because they say nothing about the expected result.
      output     the query ran but returned the wrong columns
    """
    if not candidate_sql or not candidate_sql.strip():
        return {"passed": False, "score": 0.0, "error": "no SQL found in the response", "error_kind": "no_sql"}
    exp_cols, exp_rows = expected(spec)
    try:
        got_cols, got_rows = run_sql(candidate_sql)
    except GradeError as e:
        return {"passed": False, "score": 0.0, "error": str(e), "error_kind": "execution"}
    try:
        out = compare(spec, exp_cols, exp_rows, got_cols, got_rows)
    except GradeError as e:
        return {"passed": False, "score": 0.0, "error": str(e), "error_kind": "output"}
    out["problems"] = out["problems"][:25]
    return out

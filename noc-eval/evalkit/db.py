"""Builds a fresh, sandboxed DuckDB database for one grading run.

Every trial gets its own in-memory database (clean state, nothing shared
between trials). Tables are loaded with explicit types so results never depend
on CSV type sniffing. After loading, external access is disabled and the
configuration is locked, so model-written SQL cannot read files, reach the
network, or change settings.
"""
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "generated"

SCHEMA = {
    "sites": "site_id VARCHAR, site_name VARCHAR, district VARCHAR, power_type VARCHAR",
    "cells": "cell_id VARCHAR, site_id VARCHAR, technology VARCHAR, sector INTEGER",
    "ne_clock_config": """
        site_id VARCHAR, clock_mode VARCHAR, valid_from_utc TIMESTAMP, valid_to_utc TIMESTAMP
    """,
    "pm_cell_15min": """
        cell_id VARCHAR, ne_period_start TIMESTAMP, collected_at_utc TIMESTAMP,
        call_attempts INTEGER, call_setup_success INTEGER, call_drops INTEGER,
        data_volume_mb DOUBLE, unavailable_seconds INTEGER
    """,
    "alarm_events": """
        event_id VARCHAR, site_id VARCHAR, alarm_name VARCHAR, event_type VARCHAR,
        event_ts_utc TIMESTAMP, received_at_utc TIMESTAMP
    """,
    "genset_readings": "site_id VARCHAR, reading_ts_utc TIMESTAMP, run_hours_meter DOUBLE",
    "alarm_correlation": "child_alarm VARCHAR, parent_alarm VARCHAR",
}


def ddl_text():
    """Schema as CREATE TABLE statements, shown to the model in the prompt."""
    parts = []
    for name, cols in SCHEMA.items():
        cols_fmt = ",\n    ".join(x.strip() for x in " ".join(cols.split()).split(","))
        parts.append(f"CREATE TABLE {name} (\n    {cols_fmt}\n);")
    return "\n\n".join(parts)


def connect():
    con = duckdb.connect(":memory:")
    con.execute("SET threads TO 2")
    for name, cols in SCHEMA.items():
        con.execute(f"CREATE TABLE {name} ({cols})")
        path = (DATA / f"{name}.csv").as_posix()
        con.execute(
            f"INSERT INTO {name} SELECT * FROM read_csv(?, header=true, auto_detect=false, "
            f"columns={{{', '.join(_col_spec(cols))}}}, nullstr='')",
            [path],
        )
    con.execute("SET TimeZone = 'UTC'")   # TIMESTAMPTZ results come back in UTC
    con.execute("SET enable_external_access = false")
    con.execute("SET lock_configuration = true")
    return con


def _col_spec(cols):
    out = []
    for c in " ".join(cols.split()).split(","):
        name, typ = c.strip().split(" ", 1)
        out.append(f"'{name}': '{typ}'")
    return out

"""Tiny .env loader (no extra dependency).

Reads KEY=VALUE lines from a .env file next to run_eval.py. Variables already
set in the shell win over the file. Blank lines and # comments are ignored,
values may be wrapped in single or double quotes, and an unquoted value stops
at " #" (inline comment).
"""
import os
from pathlib import Path


def load_env(path):
    path = Path(path)
    if not path.exists():
        return []
    loaded = []
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if value[:1] in ("'", '"') and value[-1:] == value[:1] and len(value) >= 2:
            value = value[1:-1]
        elif value.startswith("#"):
            value = ""                      # KEY=   # comment  -> empty
        else:
            value = value.split(" #", 1)[0].strip()
        if key and value and key not in os.environ:
            os.environ[key] = value
            loaded.append(key)
    return loaded

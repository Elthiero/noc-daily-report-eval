"""Builds the exact prompt sent to every model. Identical for all models."""
import re

from . import db

SYSTEM = (
    "You are a senior network performance and data engineer in the network "
    "operations center (NOC) of a mobile operator. You write correct, "
    "production-quality DuckDB SQL."
)

TEMPLATE = """You are working in our NOC reporting database (DuckDB). Read the data
dictionary carefully: it documents business rules that every report must follow.

<data_dictionary>
{dictionary}
</data_dictionary>

<schema>
{ddl}
</schema>

<sample_rows>
{samples}
</sample_rows>

<request>
{instruction}
</request>

Answer with exactly ONE DuckDB SQL SELECT statement (CTEs are fine) that
returns the requested columns. The tables above are already loaded. Put the
final query in a single ```sql code block. You may explain your reasoning
before the code block."""


def sample_rows(n=4):
    con = db.connect()
    parts = []
    for name in db.SCHEMA:
        cur = con.execute(f"SELECT * FROM {name} ORDER BY ALL LIMIT {n}")
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()
        lines = [" | ".join(cols)]
        lines += [" | ".join("NULL" if v is None else str(v) for v in r) for r in rows]
        parts.append(f"-- {name}\n" + "\n".join(lines))
    con.close()
    return "\n\n".join(parts)


def build(spec, dictionary):
    dictionary = re.sub(r"<!--.*?-->\s*", "", dictionary, flags=re.S)  # author notes are not sent
    return TEMPLATE.format(dictionary=dictionary.strip(), ddl=db.ddl_text(),
                           samples=sample_rows(), instruction=spec["instruction"].strip())


_SQL_BLOCK = re.compile(r"```(?:sql|SQL|duckdb)?\s*\n(.*?)```", re.DOTALL)


def extract_sql(text):
    """Return the last fenced code block, or the bare text if it looks like SQL."""
    if not text:
        return ""
    blocks = _SQL_BLOCK.findall(text)
    if blocks:
        return blocks[-1].strip()
    stripped = text.strip()
    if re.match(r"(?is)^(with|select)\b", stripped):
        return stripped
    return ""

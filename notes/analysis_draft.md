# Analysis notes (working draft, NOT for the submission)

These are Claude's notes from reading the transcripts with Thierry. They are
raw material. Before anything goes into the README, Thierry checks each claim
against the transcript and rewrites it in his own words. Exclude this folder
from the submission ZIP.

## T10 battery backup: same failure in two labs (and in our own first draft)

Transcripts:
- `results/20261031_001153/transcripts/anthropic_claude-sonnet-5-5/T10_battery_backup/trial_1.json`
- `results/20261030_234323/transcripts/nvidia_nemotron-3-ultra-550b-a55b_free/T10_battery_backup/trial_1.json`

What the grader reported (both models, identical):
- 3 of 5 rows correct (score 0.60).
- S001, outage 15:40: expected 275.0 minutes, got 0.0.
- S017, outage 21:15: expected 105.0 minutes, got 0.0.

What went wrong:
- S001 and S017 are grid-only sites: they have no GENERATOR RUNNING alarms.
- Both queries LEFT JOIN the generator instances and measure the overlap with
  `LEAST(outage_start, COALESCE(gen_end, outage_start)) - GREATEST(mains_start, gen_start)`.
- With no generator row, `gen_start` is NULL. DuckDB's `GREATEST` ignores NULL
  and returns `mains_start`, so the "generator overlap" becomes the whole
  interval from mains failure to outage start. Battery time = total minus all of
  it = 0.
- The NOC logic was right: both models found the right outages, the right
  mains failure, merged the flap at S001, kept the uncleared outage at S017, and
  got the three generator sites right (S005 127, S007 15, S013 197 minutes).

Why it matters in practice:
- 0 minutes of battery means "batteries dead on arrival": the power team would
  schedule battery replacements at sites whose batteries actually held 4.5 hours
  (S001) and almost 2 hours (S017).
- The number is physically impossible: the site stayed up after the grid
  failed with no generator, so something carried it. A NOC engineer would reject
  it at a glance. Neither model sanity-checked its output.

Our own first draft:
- The first AI-drafted answer key for T10 had exactly the same bug. The
  independent Python implementation disagreed, the hand calculation confirmed
  the Python value, and the SQL was fixed before any model ran.

Possible hot take (rewrite in your own words):
- The failure shared across labs was not a complicated NOC rule but a quiet
  NULL in interval arithmetic on the edge case "site without a generator", and
  the missing habit of checking whether a result is physically possible.

Questions for Thierry:
- At ZTE, how would a battery backup of 0 minutes have been noticed? Who would
  act on it?
- Did grid-only sites and generator sites get reported differently?

## Still to analyse

- T08 network availability: Qwen 3.5 (0.00) and Nemotron (0.00). Need the
  transcripts to see which rule was missed (missing files during an outage vs
  during NE DISCONNECTED, or the uncleared outage).
- T05 site outages: Nemotron (0.00).
- T10 Laguna (0.83): returned 6 rows instead of 5? Check which extra row.
- GLM-5.2 and DeepSeek V4 Flash on the hard tier (rerun with streaming).

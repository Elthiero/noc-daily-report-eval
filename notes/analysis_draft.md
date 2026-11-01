# Analysis notes (working draft, NOT for the submission)

> Note (31 Oct): the dataset was extended for the expert tier (T11 to T13).
> Site S001 and S017 numbers below come from the earlier dataset; the T10
> failure pattern itself is unchanged. Re-check against the final runs.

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
- In real NOC work, how would a battery backup of 0 minutes have been noticed? Who would
  act on it?
- Did grid-only sites and generator sites get reported differently?

## Still to analyse

- T08 network availability: Nemotron (0.00). Need the transcript to see which
  rule was missed (missing files during an outage vs
  during NE DISCONNECTED, or the uncleared outage).
- T05 site outages: Nemotron (0.00).
- T10 Laguna (0.83): returned 6 rows instead of 5? Check which extra row.
- Open models (Qwen, GLM, DeepSeek) through OpenRouter, if we want them in the final table.

## Pilot with the definitions guide (1 Nov): 3 frontier failures, all fair

Runs `20261101_171214` (GPT-5.5) and `20261101_170603` (Gemini 3.1 Pro).
In all three cases the model's own comments show it read the definitions
correctly. The numbers are wrong because of how the SQL treats data that is
NOT there: no CLEAR row, no outage row, no generator row.

### GPT-5.5, T05 site outages (score 0.22)
- It builds alarm instances with `LEAD(event_ts_utc)` in a query that also has
  `WHERE event_type = 'RAISE'`. SQL applies WHERE before window functions, so
  the CLEAR rows are already gone: each "instance" ends at the next RAISE of
  the site instead of at its CLEAR.
- Effect: S004 shows 1440 outage minutes (the whole day) instead of 101; S019
  1420 instead of 40; S026 and S042 lose their second outage.
- NOC view: a report saying a site was down all day when it was down 1h41
  would send a field team and trigger SLA penalties for nothing. Any shift lead
  would question 1440 minutes for a site that is carrying traffic.
- Interesting: in T08, the same model built instances correctly (LEAD in a
  separate step). Same knowledge, inconsistent execution.

### GPT-5.5, T08 network availability (score 0.00, all 8 districts wrong)
- Correct idea: use the counter file when present, otherwise the outage time
  in that period. But for a period with no outage, its LEFT JOIN returns no
  outage row, and `GREATEST(period_start, NULL)` / `LEAST(period_end, NULL)`
  ignore the NULL in DuckDB (also in PostgreSQL), so the "outage seconds" of
  every period without an outage become 900.
- Effect: every missing counter file (lost collection, NE disconnected) is
  counted as a full 15 minutes down. Availability is understated everywhere
  (Kicukiro 90.9 % instead of 94.2 %).

### Gemini 3.1 Pro, T10 battery backup (score 0.38)
- Same NULL pattern on a LEFT JOIN to generator instances: for the 5 outages at
  sites with no generator, the "generator time" becomes the whole interval and
  the battery backup is 0 minutes.
- This is the exact failure Claude Sonnet 5.5 and Nemotron made earlier, and
  the one in our own first draft of the answer key.

### Possible hot take (rewrite in your own words)
Frontier models understand the NOC definitions. They fail on absence: a site
with no generator, a period with no outage, an alarm whose CLEAR row has been
filtered out. The SQL runs, the numbers look plausible at a glance, and no
model checked whether "0 minutes of battery on a site that stayed up 4.5 hours
without grid" or "down 1440 minutes while carrying traffic" is physically
possible.

Honest caveats for the README:
- One trial each so far; final runs need 3 or more trials per task.
- The GREATEST/LEAST behaviour is engine-specific (DuckDB and PostgreSQL
  ignore NULL arguments; MySQL and Oracle return NULL). The prompt names
  DuckDB, and the models were free to use any pattern.
- With the old guide (pitfalls listed) both models passed these tasks in one
  trial; one trial is not enough to claim the guide caused the difference.

## Free-model runs (1 Nov evening), and one wording fix

Runs `final_gemma` (Gemma 4 31B, Gemini API) and `final_nemotron_free`
(Nemotron 3 Ultra, OpenRouter free), 10 tasks x 3 trials, guide before the P2
fix below. These runs are now pilots, not final.

### Fair, systematic: duplicate RAISE (Nemotron, T05 and T13, 3 of 3 trials)
- S002 (T05): the network re-sent SITE DOWN RAISE at 05:00 while the site was
  already down. Nemotron opened a second outage with no end: 2 outages and
  1115 minutes instead of 1 outage and 95 minutes.
- S005 (T13): same with a re-sent MAINS FAILURE RAISE at 03:15: 1190 power
  alarm minutes instead of 455.
- The guide is clear (an instance starts at the RAISE that made the alarm
  active), and any NOC engineer knows duplicate alarms. The old guide warned
  about it; without the warning, Nemotron falls into it every time.

### Not fair, fixed: P2 "file of a cell and period" (T01, both models)
- Gemma and Nemotron both removed re-collected files by the raw
  `ne_period_start` stamp, before converting LOCAL stamps to real time. A
  Kigali-stamped file and a UTC-stamped file with the same stamp report
  different real periods, so one was wrongly discarded (score 0.875, the same
  two rows in every failed trial).
- Two models reading the sentence the same unintended way means the wording
  was ambiguous. P2 now says two files report the same period "when they cover
  the same 15 minutes of real time". The mistake was added as
  `tasks/T01_voice_kpis/wrong/w5_dedup_before_clock_conversion.sql`.
- This is good material for the README "expert review" section: it shows the
  failures were checked, and one was traced to our own wording and fixed.

## Final runs (1 Nov night), definitions guide, fingerprint 53142634356f

Runs: `final_gpt55` (3 trials, done), `final_claude_sonnet55` (1 trial),
`final_gemini31pro` (trials 1 and 2 done, trial 3 blocked by a Gemini rate
limit), `final_gemma` (blocked by a rate limit after 4 graded trials).

11 failed trials from the three frontier models (GPT-5.5 6, Claude 2,
Gemini 3). Every one was read from `failures.txt` (inspect_run.py --sql). Two
SQL patterns explain all 11 (Gemini T11 trial 2 has both); in all 11 the NOC
rules were understood correctly.

### Pattern A: "no matching row" read as "the whole interval" (9 of 11)
A LEFT JOIN finds no outage (or no generator run), the columns are NULL, and
DuckDB's GREATEST/LEAST ignore the NULL, so the overlap becomes the full
interval instead of 0.
- T08 network availability: GPT-5.5 trial 2, Claude trial 1, Gemini trial 2.
  The three labs return IDENTICAL wrong numbers (Gasabo 96.532 instead of
  97.968, Kicukiro 90.924 instead of 94.222): every missing counter file is
  counted as 15 minutes down.
- T10 battery backup: GPT-5.5 trials 1 and 3, Claude trial 1. The 5 outages at
  grid-only sites (S001, S017, S041, S049, S057) get 0 battery minutes instead
  of 275, 105, 40, 42, 45. Same 0.375 score every time.
- T11 site daily report: GPT-5.5 trial 3, Gemini trials 1 and 2. Same mistake
  inside the availability column (S001 90.694 instead of 92.082), which also
  flips sites like S003 and S008 from GREEN to RED.
- Note GPT-5.5 trial 3 of T08 avoided it (`CASE WHEN o.site_id IS NULL THEN 0`):
  the model knows the fix but does not apply it consistently.

### Pattern B: window function after WHERE (3 of 11)
`LEAD(event_ts_utc) ... FROM ... WHERE event_type = 'RAISE'`: the CLEAR rows are
filtered out before LEAD runs, so each alarm instance ends at the next RAISE
instead of its CLEAR.
- GPT-5.5 T06 trial 2: a MAINS FAILURE "still active" makes S006's outage POWER
  instead of EQUIPMENT; S026 and S042 second outages get merged into the first.
- GPT-5.5 T08 trial 3: outages too long, availability slightly low everywhere
  (score 0.125, the closest miss).
- Gemini T11 trial 2: S004 1440 outage minutes instead of 101, S002 1059
  instead of 95 (plus pattern A in availability).

### Open model: Gemma 4 31B, T05 trial 1 (dialect)
Pairs RAISE and CLEAR with `(seq - 1) / 2`. In DuckDB `/` is float division
(`//` is integer division), so every event becomes its own zero-length
instance and no outage survives: all rows missing (score 0). A SQL dialect
mistake, not a NOC one. The prompt names DuckDB, so it is fair.

### What it means (for Thierry to rewrite)
- Pass rates hide the pattern: GPT-5.5 passed 80% of trials, but only 60% of
  tasks in all 3 trials, and T08/T10/T11 are the tasks that reconcile two
  sources (counters with alarms, mains with generator).
- The failing step is never a NOC rule. It is handling ABSENT data: a period
  with no outage, a site with no generator, an alarm whose CLEAR was filtered
  away. In a real NOC this is exactly the "missing data" problem of real NOC work.
- Sanity checks a shift lead would make (availability below the counter-only
  value; 0 minutes of battery at a site that stayed up 4.5 hours without grid)
  would have caught every pattern A failure.

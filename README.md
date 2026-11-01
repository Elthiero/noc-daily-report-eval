# Green Dashboard, Wrong Network: a NOC Daily Report Eval

**Author:** Thierry Donambi (Elthiero), former NOC Technician L1 (ZTE, Rwanda)
**Event:** micro1 Eval Hackathon, October to November 2026

## What it tests

Whether frontier AI models can produce the **daily operations report of a
mobile network operations center (NOC)** from raw network management exports,
applying every documented rule correctly. The model writes the SQL behind each
section of the report: voice KPIs, counter availability, data traffic, worst
cells, site outages, outage root cause, generator usage, network availability,
trouble tickets and battery backup.

Every task is built around the three problems that make real NOC reports
wrong while still looking fine: **missing data, incorrect data, and data that
is out of sync**. A query that ignores them runs without errors and returns a
plausible, green-looking dashboard. The numbers are simply wrong.

## Who it is for and why it matters

NOC engineers, network performance analysts and the data teams who automate
their reports. The daily report decides which sites get a field visit, which
cells get optimized, how much diesel is ordered and what management believes
about network quality. A report that shifts two hours of traffic into the
wrong day, counts a re-collected counter file twice, blames transmission for a
power failure, or loses an outage that crossed midnight sends people and money
to the wrong place. AI is increasingly used to write exactly these queries.

[YOUR EXPERIENCE: two or three sentences, in your own words, about producing
the daily report at the NOC, and a real case where missing, wrong or
unsynchronized data caused trouble.]

## How the eval works

1. `data/generate.py` deterministically creates the raw exports of a fictional
   Rwandan operator, Inyenyeri Telecom: 60 sites, 498 2G/3G/4G cells, about
   70,700 fifteen-minute counter rows, 151 alarm messages, an alarm
   correlation table and 654 generator meter readings, covering a day and a
   half. All data is synthetic.
2. `docs/data_dictionary.md` is the NOC's data guide: the tables and a precise
   definition of every term the report uses (network element clocks,
   re-collected files, alarm state and instances, outages, root cause, network
   availability, trouble tickets, battery backup, major incidents, power
   exposure, generator meters). Every answer key follows from these
   definitions.
3. Each task is one section of the daily report (`tasks/<id>/instruction.md`).
   The model receives the data guide, the schema, a few sample rows and the
   request, and must answer with one DuckDB SQL query.
4. The grader runs the query in a fresh, sandboxed DuckDB database and compares
   the result table with the reference solution's table.

The model never sees reference solutions, expected results or the grader. The
prompt is identical for every model and saved with each run.

## Design choice: definitions, not warnings

Real operator documentation defines terms; it does not list the mistakes
people make with them. The data guide follows that: every term has an exact
definition, so each answer is defensible, but no sentence points at a
pitfall. For example, power alarm minutes are defined as "the minutes of the
report day during which at least one power alarm is active"; the guide does
not add "overlapping alarms count once". Knowing where the definition bites
(overlaps, ties at the same second, alarms with no clear, sites with no
generator) is the expertise being tested.

An earlier version of the guide also listed those pitfalls explicitly. It is
kept as `docs/data_dictionary_with_warnings.md` and can be used with
`run_eval.py --guide with_warnings`, to measure how much the warnings help.
The task requests are written the same way, as a shift lead would ask, with
no rule numbers.

## Tasks

Tasks come in three tiers. T01 to T07 each isolate a few rules (one report
section). T08 to T10 combine counters and alarms, or several alarm types, the
way the real report does. T11 to T13 (expert tier) are what a NOC shift lead
actually needs: the whole site summary in one query, major incident
escalation, and power exposure, where every rule interacts with the others.

| Task | Report section | Why it is hard |
|---|---|---|
| T01 voice_kpis | CSSR and call drop rate by district and technology | Five network elements stamped counters in Kigali time until their clock was fixed mid-morning; the clock mode must be read at collection time. Truncated counter files were re-collected. KPIs must be computed from summed counters, not averaged percentages. |
| T02 cell_availability | Counter availability per cell | Missing counter files must be excluded, neither counted as downtime nor as uptime, while re-collected files must not be counted twice. |
| T03 data_traffic | Data volume in GB by district and technology | Same synchronization and duplicate traps, on traffic totals. |
| T04 worst_cells | Top 10 cells by drop rate | Minimum traffic threshold (low-traffic cells with very high rates must be excluded), exact ranking on summed counters, and the traps above. |
| T05 site_outages | Outage count and minutes per site | Alarm messages arrive out of order; duplicate raises, orphan clears, flaps under 5 minutes to merge, an outage crossing local midnight and one never cleared. |
| T06 outage_root_cause | Power, transmission or equipment per outage | Only alarms active at the outage start count, power has priority over a link that went down because the site lost power, and an earlier, already cleared mains failure must not be blamed. |
| T07 generator_run_hours | Generator run hours per site | Cumulative meters reset to 0 after a replacement, missing and duplicated readings, and a generator running across local midnight. |
| T08 network_availability | Availability per district from counters and alarms | Missing counter files mean different things: a site that was down sends no files (down), a site disconnected from the management system keeps carrying traffic (up), a lost file is up. Only the alarms tell them apart, including an outage that was never cleared. |
| T09 trouble_tickets | Tickets after alarm correlation | One ticket per root alarm: children (battery low, link down, site down) are absorbed only while a parent is still active; an earlier, already cleared mains failure is not a parent; flaps, duplicate raises and generator alarms open no extra tickets. |
| T10 battery_backup | Battery backup time before power outages | Time since the mains failure minus the time the generator carried the site (two separate runs on one site), measured from the true start (not a re-sent raise), not cut at local midnight, on merged outages. |
| T11 site_daily_report | One row per site: outage minutes, network availability, tickets, data, generator hours, worst root cause, RED/AMBER/GREEN status | Every rule at once. Per-site summaries must be joined without fan-out (a site with two outages and two tickets must not count four of each), non-generator sites need NULL generator hours (not 0), and the worst root cause is that of the longest outage, which at one site is not the first. |
| T12 major_incidents | Districts with 3 or more sites down at the same time | A fiber cut takes down a district; one site flaps for 2 minutes (must not split the incident), a fourth site goes down at the exact second another recovers (must not split it or inflate the peak), and in another district a site that was never cleared joins a regional power cut around local midnight. A similar cluster just after local midnight belongs to the next day. |
| T13 power_exposure | Minutes with a power alarm, and minutes on mains failure without a generator | Mains failure and battery low overlap and must be counted once (a union of intervals, not a sum); grid-only sites have no generator rows at all; alarms start the evening before and some are never cleared. |

[YOUR REVIEW: for each task, add one sentence on why an analyst at a NOC would
get it wrong, from your own experience.]

## Grading

Code-based and deterministic. No LLM judge.

- **Execution feedback, never answer feedback.** If a query cannot run
  (syntax or runtime error) or no query is found, the model is shown only the
  database error message and may fix it, up to 2 times (`--repair-attempts`).
  It is never told whether its result is correct. This mirrors how an engineer
  works and ensures failures reflect NOC logic, not SQL dialect slips. The
  report shows both the final pass rate and the first-try pass rate.
- **Cut-off answers are not wrong answers.** If a model's answer is cut off
  by the output token limit (32,000 by default, `--max-tokens`), it is asked
  for the complete query instead of being shown a misleading SQL error, and
  the report counts cut-off answers separately.

- The answer must be exactly one read-only `SELECT`.
- Column names must match (any order, any case). Row order never matters.
- Rows are matched on key columns. Percentages are compared with a tolerance
  of 0.01 (0.001 for network availability), GB with 0.001, minutes and hours
  with 0.01, counts exactly. Text is compared case-insensitively and
  timestamps are normalized to UTC.
- **Pass** = every expected row matched and no extra or duplicate rows.
- **Partial credit** = matched rows / max(expected rows, returned rows).

### How the grader was validated

`python validate_graders.py` (under a minute, no API key) checks, for every
task:

1. the reference solution passes;
2. an **independent pure-Python implementation** of the same rules
   (`reference/python_reference.py`, no SQL) gives exactly the same answer;
3. three equivalent rewrites of the reference (reordered columns with shuffled
   rows, upper-case aliases, trailing semicolon) all pass: no false fails on
   formatting;
4. four equivalent answers typed differently also pass: lower-case text,
   timestamps with time zone, dates as text, DECIMAL numbers;
5. four or more deliberately wrong solutions per task (53 in total, in
   `tasks/<id>/wrong/`), each encoding one realistic mistake, all **run
   without error** and fail on their logic (a crash would prove nothing);
6. the sandbox blocks file access, multiple statements, DDL and settings
   changes.

Current status: all checks pass.

## How to run

Requirements: Python 3.10 or newer.

```bash
pip install -r requirements.txt

python data/generate.py          # optional: regenerate the data (byte-identical)
python validate_graders.py       # validate the graders
python run_eval.py --models oracle --trials 1     # free smoke test

# see prompt size and number of calls before spending anything
python run_eval.py --models <model> --trials 3 --estimate

# real runs: the prefix picks the provider, set only the keys you use
export GEMINI_API_KEY=...     # gemini:<model>
export EVAL_API_KEY=...       # no prefix = OpenRouter
python run_eval.py --models openai:<model-id> gemini:<model-id> --trials 5
python run_eval.py --models <provider/model> --trials 3 --budget-usd 2   # OpenRouter spending cap
```

Not sure which model ids exist? `python list_models.py openrouter --free` lists
free OpenRouter text models; `python list_models.py openai|anthropic|gemini`
lists the models your key can call, with the prefix to use.

Supported prefixes: `openai:`, `anthropic:`, `gemini:`,
`deepseek:`, `kimi:` (each with its own key variable, see `.env.example`), and
no prefix for OpenRouter or any OpenAI-compatible endpoint (`EVAL_BASE_URL`).
The runner stops before starting if a needed key is missing. OpenRouter
reports cost in USD. For OpenAI, Anthropic, Gemini, DeepSeek and Kimi, pass the
provider's prices so cost is computed from the token counts and `--budget-usd`
can stop the run: `--price-in 1.25 --price-out 10` (USD per 1M tokens, from the
provider's price page). Token usage is saved in every transcript.

### Chat apps without an API key (manual mode)

Answers copied from chat apps can be graded with the same grader:

```bash
python run_eval.py --models oracle --export-prompts manual_prompts
# paste each prompt into a NEW chat, save the full answer as
# manual_runs/<model-label>/<task_id>/trial_<n>.txt
python grade_manual.py
```

Chat apps add their own hidden instructions and can change without notice, so
these results are reported separately from API runs and are less
reproducible. The saved answers are included as transcripts.

Every summary records an **eval fingerprint**, a short hash of the data, the
data guide, the task requests and the answer keys. Only runs with the same
fingerprint are compared in the results tables.

Each run writes `results/<run_id>/` with the exact prompts, one transcript per
trial (`transcripts/<model>/<task>/trial_<n>.json`), `results.jsonl`,
`summary.md` and `summary.json`. API errors (including a server error while the model is fixing its
query) are reported separately and never counted as model failures;
`--resume` re-runs them.

Pinned versions: duckdb 2.0.0, requests 2.34.2, pytz 2026.6.

## Results

[FINAL RESULTS TO COME: multi-trial runs on frontier models, pasted from
`results/<run_id>/summary.md`.]

| Model (version, settings) | Trials per task | Pass rate | pass^k | Cost per full run |
|---|---|---|---|---|
| | | | | |

### Development runs (1 trial per task, not the final evidence)

These single-trial runs were used to check that the tasks are fair and hard
enough. They are kept in `results/` for transparency. They were made on an
earlier version of the dataset (before the expert-tier scenarios were added on
31 October) and with the guide that still listed the pitfalls (now
`--guide with_warnings`), so their exact numbers differ from the current
answer keys.

Easy tier (T01 to T04, T07): [TO FILL: easy-tier runs on the final models.]

Hard tier (T05, T06, T08, T09, T10), one trial each:

| Model | Run | T05 | T06 | T08 | T09 | T10 | Passed |
|---|---|---|---|---|---|---|---|
| Claude Sonnet 5.5 (Anthropic API) | `20261031_001153` | pass | pass | pass | pass | fail (0.60) | 4/5 |
| Nemotron 3 Ultra 550B (OpenRouter, free) | `20261030_234323` | fail (0.00) | pass | fail (0.00) | pass | fail (0.60) | 2/5 |
| Laguna S 2.1 (OpenRouter, free) | `20261030_235419` | API error | fail (SQL error) | fail (SQL error) | pass | fail (0.83) | 1/4 |
| GPT-5.5 `gpt-5.5-2026-04-23` (OpenAI API) | `20261031_002959` | pass | pass | pass | pass | pass | 5/5 |
| Gemini 3.1 Pro Preview (Gemini API) | `20261031_003006` | pass | pass | pass | pass | pass | 5/5 |

Numbers in brackets are partial credit (share of expected rows matched).
In run `20261031_003006` every first Gemini answer was cut off by the then
16,000-token output limit while it was still reasoning; it passed after being
asked again. That was a harness limit, not a model error, so the default limit
was raised to 32,000 and cut-off answers are now reported separately.

### Per-task failure analysis

[YOUR ANALYSIS after reading the transcripts: for each task, which models
failed, which rule they broke, and a link to a representative transcript.
Include at least one task where a model came close.]

## Main failure mode and hot take

[YOUR TAKEAWAY: the single most important pattern you saw.]

## Cost and runtime

- Grader validation: under a minute, free.
- Each prompt is about 12,000 to 13,500 characters: roughly 3,000 to 5,500
  input tokens depending on the model's tokenizer.
- Claude Sonnet 5.5, hard tier, 1 trial: about 29,000 input and 18,000 output
  tokens in total (token counts in each transcript).
- Model runs for the final table: [fill in from summary.json].

## Provenance

- All data is synthetic, generated by `data/generate.py` (seed 20261027).
  Inyenyeri Telecom is fictional. No data from ZTE, any operator or any client
  was used.
- KPI definitions follow common operator practice (summed counters, ratio
  computed once) and are stated in the data guide, so models are graded on
  applying them, not on remembering them.
- Built during the hackathon (October 30 to November 9, 2026). The grader and
  harness pattern was first prototyped earlier in the same hackathon on a
  mobile money dataset and then reused. No tasks were copied from existing
  benchmarks.

## AI use

AI tools (Claude) helped draft the data generator, harness, grader, data guide
and first versions of the reference and wrong solutions, based on the author's
description of NOC work (daily report, alarms, KPIs, power and transmission
monitoring, and recurring problems of missing, wrong and unsynchronized data).
[YOUR REVIEW NOTE: describe how you reviewed each task, reference answer and
rule, and what you changed.] The failure analysis was written by the author
from the run transcripts.

The validation process caught a mistake in an AI-drafted reference solution:
the first draft of the T10 answer key used `GREATEST`/`LEAST` on a `LEFT JOIN`
with no matching generator row, and because DuckDB's `GREATEST` ignores NULL it
gave 0 battery minutes to sites without a generator. The independent Python
implementation disagreed, the hand calculation (for example S001: mains failure
at 11:05, outage at 15:40, 275 minutes) confirmed the Python answer, and the SQL
was fixed before any model was run.

## Repository layout

```
data/generate.py               deterministic synthetic data generator
data/generated/*.csv           the generated exports
docs/data_dictionary.md        NOC data guide given to every model (definitions)
docs/data_dictionary_with_warnings.md  earlier guide that also lists the pitfalls (comparison only)
tasks/<id>/instruction.md      the report request given to the model
tasks/<id>/task.json           output columns, keys, tolerances, rules tested
tasks/<id>/reference.sql       reference solution (never shown to models)
tasks/<id>/wrong/*.sql         deliberately wrong solutions (grader tests)
reference/python_reference.py  independent non-SQL reference implementation
evalkit/                       sandboxed DB, grader, prompt builder, API clients
validate_graders.py            grader validation
run_eval.py                    harness (API runs)
grade_manual.py                grades answers copied from chat apps
list_models.py                 lists usable model ids (OpenRouter, OpenAI, Anthropic, Gemini)
inspect_run.py                 shows why trials failed, from saved transcripts
make_report.py                 HTML report comparing models: leaderboard, task grid, every trial
results/                       run outputs and transcripts
```

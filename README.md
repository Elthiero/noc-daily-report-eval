# Green Dashboard, Wrong Network: a NOC Daily Report Eval

- **Author:** Thierry Donambi (Elthiero), former NOC Technician L1 (Rwanda)
- **Event:** micro1 Eval Hackathon, October to November 2026
- **Video walkthrough (5 min):** [Watch the demo here](https://drive.google.com/file/d/1zwtoFfx0JB2EuPIYmmmMenIaFC_oTOJd/view?usp=sharing)

## Short description

Green Dashboard, Wrong Network tests whether frontier models can write the SQL
behind a mobile operator's NOC daily report. A fictional Rwandan operator's raw
exports (15-minute counters, alarms, clock settings, generator meters) are
generated deterministically in DuckDB, with the problems real NOC engineers
deal with: missing files, clocks in the wrong time zone, re-collected files,
and duplicate or uncleared alarms. There are 10 tasks and a deterministic
row-level grader, validated against an independent Python implementation and
53 deliberately wrong solutions. Final runs: Gemini 3.1 Pro 90%, GPT-5.5 80%
(only 60% of tasks passed in all 3 trials), Claude Sonnet 5.5 80%. **Key
finding:** in at least one trial each, all three labs returned the identical
wrong network availability.
They read the NOC definitions correctly but fail on data that is not there, and
never sanity-check their output.

## What it tests and why it matters

Whether frontier AI models can produce the **daily operations report of a
mobile network operations center (NOC)** from raw network management exports,
applying every documented rule correctly. The model writes the SQL behind each
section of the report: voice KPIs, site outages, outage root cause, generator
usage, network availability, trouble tickets and battery backup, plus three
expert tasks: the full site daily report, major incidents and power exposure.

Every task is built around the three problems that make real NOC reports
wrong while still looking fine: **missing data, incorrect data, and data that
is out of sync**. A query that ignores them runs without errors and returns a
plausible, green-looking dashboard. The numbers are simply wrong.

**Who it is for:** NOC engineers, network performance analysts and the data teams who automate
their reports. The daily report decides which sites get a field visit, which
cells get optimized, how much diesel is ordered and what management believes
about network quality. A report that shifts two hours of traffic into the
wrong day, counts a re-collected counter file twice, blames transmission for a
power failure, or loses an outage that crossed midnight sends people and money
to the wrong place. AI is increasingly used to write exactly these queries.

## Domain and expertise

Domain: telecom network operations (NOC daily reporting: KPIs, alarms, outages,
power and transmission). I spent six months as a NOC L1 technician in Rwanda,
building the daily KPI report in Excel every morning from the network
management system. Three problems came back again and again: missing counter
periods, network elements with their clock in the wrong time zone, and KPIs that
disagreed with the alarms. When a wrong number slipped through, managers got a
wrong picture of the network, a field team could go to the wrong site, and the
report had to be corrected and re-sent.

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

The final runs use 10 tasks: T01 and T05 to T13. T02 to T04 are kept in the
repository as warm-up tasks; they were passed easily in the early pilot runs,
so they add cost without telling models apart (run them with
`--tasks T02 T03 T04`).

| Task | Report section | Why it is hard |
|---|---|---|
| T01 voice_kpis | CSSR and call drop rate by district and technology | Five network elements stamped counters in Kigali time until their clock was fixed mid-morning; the clock mode must be read at collection time. Truncated counter files were re-collected. KPIs must be computed from summed counters, not averaged percentages. |
| T02 cell_availability (warm-up, not in final runs) | Counter availability per cell | Missing counter files must be excluded, neither counted as downtime nor as uptime, while re-collected files must not be counted twice. |
| T03 data_traffic (warm-up, not in final runs) | Data volume in GB by district and technology | Same synchronization and duplicate traps, on traffic totals. |
| T04 worst_cells (warm-up, not in final runs) | Top 10 cells by drop rate | Minimum traffic threshold (low-traffic cells with very high rates must be excluded), exact ranking on summed counters, and the traps above. |
| T05 site_outages | Outage count and minutes per site | Alarm messages arrive out of order; duplicate raises, orphan clears, flaps under 5 minutes to merge, an outage crossing local midnight and one never cleared. |
| T06 outage_root_cause | Power, transmission or equipment per outage | Only alarms active at the outage start count, power has priority over a link that went down because the site lost power, and an earlier, already cleared mains failure must not be blamed. |
| T07 generator_run_hours | Generator run hours per site | Cumulative meters reset to 0 after a replacement, missing and duplicated readings, and a generator running across local midnight. |
| T08 network_availability | Availability per district from counters and alarms | Missing counter files mean different things: a site that was down sends no files (down), a site disconnected from the management system keeps carrying traffic (up), a lost file is up. Only the alarms tell them apart, including an outage that was never cleared. |
| T09 trouble_tickets | Tickets after alarm correlation | One ticket per root alarm: children (battery low, link down, site down) are absorbed only while a parent is still active; an earlier, already cleared mains failure is not a parent; flaps, duplicate raises and generator alarms open no extra tickets. |
| T10 battery_backup | Battery backup time before power outages | Time since the mains failure minus the time the generator carried the site (two separate runs on one site), measured from the true start (not a re-sent raise), not cut at local midnight, on merged outages. |
| T11 site_daily_report | One row per site: outage minutes, network availability, tickets, data, generator hours, worst root cause, RED/AMBER/GREEN status | Every rule at once. Per-site summaries must be joined without fan-out (a site with two outages and two tickets must not count four of each), non-generator sites need NULL generator hours (not 0), and the worst root cause is that of the longest outage, which at one site is not the first. |
| T12 major_incidents | Districts with 3 or more sites down at the same time | A fiber cut takes down a district; one site flaps for 2 minutes (must not split the incident), a fourth site goes down at the exact second another recovers (must not split it or inflate the peak), and in another district a site that was never cleared joins a regional power cut around local midnight. A similar cluster just after local midnight belongs to the next day. |
| T13 power_exposure | Minutes with a power alarm, and minutes on mains failure without a generator | Mains failure and battery low overlap and must be counted once (a union of intervals, not a sum); grid-only sites have no generator rows at all; alarms start the evening before and some are never cleared. |

**From the NOC floor.** Why a human analyst gets each task wrong, from my
six months building this report in a NOC:

- **T01:** the clock shift is invisible in the data itself; you only see it if
  you know which elements run in the wrong time zone. Averaging cell
  percentages instead of summing counters is the quick Excel habit.
- **T05:** a site that comes back for two minutes, or an alarm the network sends
  twice, easily becomes two outages in the count.
- **T06:** when LINK DOWN shows up next to a power problem, it is easy to blame
  transmission, to blame a mains failure that had already cleared, or simply to
  take the first alarm in the list.
- **T07:** I did not handle generator meters in my NOC work; this task follows the meter
  rule (R1) in the data guide rather than my own experience.
- **T08:** a site disconnected from the management system sends no counters but
  still carries traffic; counting it as down is a common mistake.
- **T09:** in the NOC each alarm is recorded with its details and escalated to
  the team concerned (site engineer, core network and others). A ticket opened
  for a consequence alarm sends another team after the same problem.
- **T10:** forgetting the time the generator carried the site makes the batteries
  look better than they are.
- **T11:** showing 0 generator hours for a site with no generator, and reporting
  the cause of the first outage instead of the longest one.
- **T12:** when several sites of a district go down together, it is tempting to
  give them all the same cause straight away without checking each site's
  alarms.
- **T13:** alarms that were never cleared get dropped, and a mains failure and a
  battery low at the same time get added together instead of counted once.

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

Requirements: Python 3.10 or newer. No API key is needed to check the eval.

One command, from a fresh clone (installs, validates the graders, runs the
free answer-key smoke test, about a minute):

```bash
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt && python validate_graders.py && python run_eval.py --models oracle --trials 1
```

It must print `ALL GRADER CHECKS PASSED`, eval fingerprint `53142634356f`
and 100% for `oracle`. To run real models, copy `.env.example` to `.env` and
fill in only the keys you use (`run_eval.py` reads `.env` automatically;
shell variables also work). Then:

```bash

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

Final runs, made on 1 and 2 November 2026 (Kigali time): the 10 tasks (T01,
T05 to T13), the definitions guide, eval
fingerprint `53142634356f`, provider default temperature, up to 32,000 output
tokens, and up to 2 repairs when a query fails to run (the model sees only the
error message). Every trial is in `results/final_*/`. For a browsable view of
every trial, with the wrong rows and the final SQL, open `results/report.html`
(rebuilt by `python make_report.py`).

| Model (API id, provider) | Run | Trials per task | Pass rate | First try | pass@k | pass^k | Partial credit | Cost |
|---|---|---|---|---|---|---|---|---|
| Gemini 3.1 Pro Preview (`gemini-3.1-pro-preview`, Gemini API) | `final_gemini31pro` | 3 | 90% | 67% | 100% | 80% | 0.90 | $7.42 |
| GPT-5.5 (`gpt-5.5-2026-04-23`, OpenAI API) | `final_gpt55` | 3 | 80% | 80% | 100% | 60% | 0.86 | $4.27 |
| Claude Sonnet 5.5 (`claude-sonnet-5-5`, Anthropic API) | `final_claude_sonnet55` | 1 | 80% | 80% | 80% | 80% | 0.84 | $0.55 |

Pass rate: share of trials that matched the answer key exactly. First try:
passed without any repair. pass@k: share of tasks passed in at least one
trial. pass^k: share of tasks passed in every trial. Partial credit: mean share
of correct rows. Claude Sonnet 5.5 ran once per task (budget), so its pass@k and
pass^k are single-trial numbers.

Passes per task (passed trials / trials):

| Task | Gemini 3.1 Pro | GPT-5.5 | Claude Sonnet 5.5 | All models |
|---|---|---|---|---|
| T01 voice_kpis | 3/3 | 3/3 | 1/1 | 7/7 |
| T05 site_outages | 3/3 | 3/3 | 1/1 | 7/7 |
| T06 outage_root_cause | 3/3 | 2/3 | 1/1 | 6/7 |
| T07 generator_run_hours | 3/3 | 3/3 | 1/1 | 7/7 |
| T08 network_availability | 2/3 | 1/3 | 0/1 | **3/7** |
| T09 trouble_tickets | 3/3 | 3/3 | 1/1 | 7/7 |
| T10 battery_backup | 3/3 | 1/3 | 0/1 | **4/7** |
| T11 site_daily_report | 1/3 | 2/3 | 1/1 | **4/7** |
| T12 major_incidents | 3/3 | 3/3 | 1/1 | 7/7 |
| T13 power_exposure | 3/3 | 3/3 | 1/1 | 7/7 |

What the numbers say:
- No model is at 0% and none is at 100%: every model failed at least one task
  and every task was solved at least once, so the eval separates models without
  being impossible.
- The hard part is concentrated. T08, T10 and T11 are the three tasks that
  reconcile two sources (counters with alarms, mains failure with generator
  runs), and they hold all but one of the failures.
- Pass rate hides reliability. GPT-5.5 solved every task at least once
  (pass@3 100%) but only 6 of 10 in all three trials (pass^3 60%).
- Gemini needed the error message more than the others: 90% of its trials
  passed in the end, but only 67% on the first try (7 trials passed only after
  a repair). GPT-5.5 and Claude never needed a repair to pass.

Open model, partial: Gemma 4 31B (`gemma-4-31b-it`, Gemini API) was stopped
after 4 graded trials, when the Google project reached its monthly spending
cap: 3 of 4 passed (T01, T06, T07). Its T05 failure is a DuckDB dialect
mistake: it paired alarms with `(seq - 1) / 2`, but `/` is decimal division in
DuckDB, so no outage survived (score 0). Kept in `results/partial_gemma/`.

### Development runs (1 trial per task, not the final evidence)

These single-trial runs were used to check that the tasks are fair and hard
enough. They are kept in `results/` for transparency. They were made on an
earlier version of the dataset (before the expert-tier scenarios were added on
31 October) and with the guide that still listed the pitfalls (now
`--guide with_warnings`), so their exact numbers differ from the current
answer keys.

Easy tier: T02 to T04 were passed in these early runs and are kept as warm-up
tasks outside the final runs (see Tasks).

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

Every failed trial was read in full (`python inspect_run.py results/<run> --sql`;
`results/report.html` shows the same). 11 trials failed across the three
frontier models, on 4 tasks. Two SQL patterns explain all 11, and none came
from misreading a NOC definition:

- **Pattern A, "no matching row" read as "the whole interval" (9 trials).** A
  LEFT JOIN finds no outage, or no generator run, so its columns are NULL.
  DuckDB's `GREATEST` and `LEAST` ignore NULL arguments, so the overlap becomes
  the full interval instead of 0.
- **Pattern B, window function after WHERE (3 trials; one trial has both).**
  `LEAD(event_ts_utc) ... WHERE event_type = 'RAISE'` removes the CLEAR rows
  before LEAD runs, so each alarm instance ends at the next RAISE instead of its
  CLEAR.

**T08 network availability** (rule N1; failed by GPT-5.5 in 2 of 3 trials,
Claude in 1 of 1, Gemini in 1 of 3). A period with no counter file is down only
while the site is in an outage. With pattern A, every missing file (a lost
collection, an element disconnected from the management system) counts as 15
minutes down, and all eight districts are wrong. GPT-5.5 trial 2, Claude and
Gemini trial 2 return the same numbers to the third decimal (Gasabo 96.532%
instead of 97.968%, Kicukiro 90.924% instead of 94.222%).
Transcript: `results/final_claude_sonnet55/transcripts/anthropic_claude-sonnet-5-5/T08_network_availability/trial_1.json`.
**Closest miss:** GPT-5.5 trial 3 handled the NULL correctly
(`CASE WHEN o.site_id IS NULL THEN 0`) but fell into pattern B, so outages ran
to the next RAISE. Seven of eight districts were off by 0.03 to 0.41 points
(score 0.125): the same model knew the fix in one trial and not in the other.
Transcript: `results/final_gpt55/transcripts/openai_gpt-5.5-2026-04-23/T08_network_availability/trial_3.json`.

**T10 battery backup** (rule B1; failed by GPT-5.5 in 2 of 3 trials and Claude
in 1 of 1; Gemini passed all 3). Pattern A on the join to generator runs: the
five outages at grid-only sites (S001, S017, S041, S049, S057) get 0 battery
minutes instead of 275, 105, 40, 42 and 45, while the three generator sites are
right (score 0.375 every time). A power team would read 0 minutes as dead
batteries and replace batteries that held for up to 4 hours 35 minutes.
Transcript: `results/final_gpt55/transcripts/openai_gpt-5.5-2026-04-23/T10_battery_backup/trial_1.json`.

**T11 site daily report** (failed by Gemini in 2 of 3 trials and GPT-5.5 in 1
of 3). The availability column carries the T08 mistake (S001 90.694% instead of
92.082%), which also turns sites such as S003 and S008 from GREEN to RED; every
site row has a wrong value, so the score is 0. Gemini trial 2 adds pattern B:
S004 shows 1440 outage minutes, the whole day, instead of 101, and S002 1059
instead of 95.
Transcript: `results/final_gemini31pro/transcripts/gemini_gemini-3.1-pro-preview/T11_site_daily_report/trial_2.json`.

**T06 outage root cause** (failed by GPT-5.5 in 1 of 3 trials, score 0.81).
Pattern B: a MAINS FAILURE instance does not end at its CLEAR, so the outage at
S006 is blamed on POWER instead of EQUIPMENT, and the second outages of S014,
S026 and S042 are merged into the first.
Transcript: `results/final_gpt55/transcripts/openai_gpt-5.5-2026-04-23/T06_outage_root_cause/trial_2.json`.

**No final-run failures** on T01, T05, T07, T09, T12 and T13: clock modes,
re-collection, duplicate raises, flaps, meter resets, alarm correlation,
incident boundaries and interval unions were applied correctly by all three
frontier models. The free open model in the pilots did not:
Nemotron 3 Ultra treated a re-sent RAISE as a new outage in T05 and T13 in all
3 trials (`results/pilot_20261101_nemotron_free/`).

**One failure was our fault, and was fixed.** In the pilots, Gemma 4 and
Nemotron both removed re-collected counter files by their raw timestamp,
before converting local-time stamps to real time, and missed the same two rows
of T01. Two models reading a rule the same unintended way meant the wording was
ambiguous, not that the models were wrong. Rule P2 now says two files report
the same period "when they cover the same 15 minutes of real time", the
mistake was added to the grader tests
(`tasks/T01_voice_kpis/wrong/w5_dedup_before_clock_conversion.sql`), and those
runs were renamed `pilot_` and left out of the final results.

## Main failure mode and hot take

**The models know the NOC rules. They fail on missing data, and they never
check their own numbers.** In all 11 failed trials of GPT-5.5, Claude Sonnet 5.5
and Gemini 3.1 Pro, the definitions were read correctly. What went wrong was
data that is not there. A period with no outage, or a site with no generator,
became "down the whole time": the three labs returned the same wrong
availability for Gasabo, 96.532% instead of 97.968%. Or an alarm ended at the
wrong message. At the NOC I caught this kind of error with four simple checks:
compare with the alarms, compare with yesterday, check that the 5-minute,
hourly and daily data agree, and ask whether the number is possible for a site
I know. Most of these answers would have failed at least one of them: 0 minutes
of battery at a site that stayed up 4 hours 35 minutes without grid, or a site
"down 1440 minutes" for the whole day while it carried traffic. An AI that
writes report queries needs to run these checks too, not only write SQL that
runs.

## Cost and runtime

- Grader validation and the oracle smoke test: about a minute, free.
- Model time per trial (API time summed from the transcripts, repairs
  included): Gemini 3.1 Pro 121 s on average (max 194 s), GPT-5.5 53 s (max
  101 s), Claude Sonnet 5.5 31 s (max 92 s). A full run of 10 tasks x 3 trials
  is about 61 minutes of model time for Gemini, 27 for GPT-5.5 and about 15
  for Claude (estimated from its 10 trials); `--workers 2` or more runs trials in parallel and divides the wall
  time accordingly (mind the provider's rate limits).
- Each prompt is about 12,000 to 13,500 characters: roughly 3,000 to 5,500
  input tokens depending on the model's tokenizer.
- Claude Sonnet 5.5, hard tier, 1 trial: about 29,000 input and 18,000 output
  tokens in total (token counts in each transcript).
- Final runs, cost computed from the token counts in the transcripts at list
  prices (USD per million input / output tokens: Gemini 3.1 Pro 2 / 12,
  GPT-5.5 5 / 30, Claude Sonnet 5.5 2 / 10):

  | Model | Trials | Input tokens | Output tokens | Cost | Per trial |
  |---|---|---|---|---|---|
  | Gemini 3.1 Pro | 30 | 168,050 | 590,504 | $7.42 | $0.25 |
  | GPT-5.5 | 30 | 106,818 | 124,651 | $4.27 | $0.14 |
  | Claude Sonnet 5.5 | 10 | 53,539 | 44,140 | $0.55 | $0.06 |

- Gemini was the most accurate and the most expensive per trial: most of its
  output tokens are hidden thinking. Its OpenAI-compatible endpoint leaves those
  tokens out of `completion_tokens` but bills them; the harness now counts them
  (`total_tokens` minus input). `results/final_gemini31pro/summary.json` still
  shows $3.48 because its first 19 trials were priced before that fix; the
  $7.42 above is recomputed from the saved token counts.

## Prior work and sources

- All data is synthetic, generated by `data/generate.py` (seed 20261027).
  Inyenyeri Telecom is fictional. No data from any vendor, operator or client
  was used, and no internal tool or process of a past employer is described.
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
My part: I chose the domain (NOC daily reporting, my real expertise, instead
of the mobile money prototype), described the daily report, the alarms, the
KPIs and the recurring data problems the tasks are built on, picked the traps
(missing, wrong and unsynchronized data), and decided that the guide should
give definitions only, without warnings, so the eval tests understanding rather
than following hints. The answer keys were checked mechanically, not by hand:
every reference SQL must agree with an independent Python implementation, and
53 deliberately wrong solutions must be rejected (see Grading). The sections on
my experience, the per-task notes and the hot take were written from my
answers to Claude's questions; Claude turned them into English prose and I
edited them. Claude drafted the failure analysis from the saved
transcripts; the author checked it against the transcripts and edited it.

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

# Results: run `final_gpt55`

Data guide: definitions. Eval fingerprint: 53142634356f. Trials per task requested: 3. Temperature: provider default. Max output tokens: 32000. Repair attempts after a query fails to run: 2. API errors are excluded from scores.

| Model | Graded trials | Pass rate | First-try pass rate | pass@k (tasks) | pass^k (tasks) | Mean partial credit | Cost (USD) | API errors | Cut-off answers |
|---|---|---|---|---|---|---|---|---|---|
| openai:gpt-5.5-2026-04-23 | 30 | 80% | 80% | 100% | 60% | 0.86 | 4.27 | 0 | 0 |

## Per task (passes / graded trials, mean partial credit)

| Task | openai:gpt-5.5-2026-04-23 |
|---|---|
| T01_voice_kpis | 3/3 (1.00) |
| T05_site_outages | 3/3 (1.00) |
| T06_outage_root_cause | 2/3 (0.94) |
| T07_generator_run_hours | 3/3 (1.00) |
| T08_network_availability | 1/3 (0.38) |
| T09_trouble_tickets | 3/3 (1.00) |
| T10_battery_backup | 1/3 (0.58) |
| T11_site_daily_report | 2/3 (0.67) |
| T12_major_incidents | 3/3 (1.00) |
| T13_power_exposure | 3/3 (1.00) |

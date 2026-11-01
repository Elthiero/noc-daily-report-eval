# Results: run `final_claude_sonnet55`

Data guide: definitions. Eval fingerprint: 53142634356f. Trials per task requested: 1. Temperature: provider default. Max output tokens: 32000. Repair attempts after a query fails to run: 2. API errors are excluded from scores.

| Model | Graded trials | Pass rate | First-try pass rate | pass@k (tasks) | pass^k (tasks) | Mean partial credit | Cost (USD) | API errors | Cut-off answers |
|---|---|---|---|---|---|---|---|---|---|
| anthropic:claude-sonnet-5-5 | 10 | 80% | 80% | 80% | 80% | 0.84 | 0.55 | 0 | 0 |

## Per task (passes / graded trials, mean partial credit)

| Task | anthropic:claude-sonnet-5-5 |
|---|---|
| T01_voice_kpis | 1/1 (1.00) |
| T05_site_outages | 1/1 (1.00) |
| T06_outage_root_cause | 1/1 (1.00) |
| T07_generator_run_hours | 1/1 (1.00) |
| T08_network_availability | 0/1 (0.00) |
| T09_trouble_tickets | 1/1 (1.00) |
| T10_battery_backup | 0/1 (0.38) |
| T11_site_daily_report | 1/1 (1.00) |
| T12_major_incidents | 1/1 (1.00) |
| T13_power_exposure | 1/1 (1.00) |

# Results: run `20261101_171214`

Data guide: definitions. Trials per task requested: 1. Temperature: provider default. Max output tokens: 32000. Repair attempts after a query fails to run: 2. API errors are excluded from scores.

| Model | Graded trials | Pass rate | First-try pass rate | pass@k (tasks) | pass^k (tasks) | Mean partial credit | Cost (USD) | API errors | Cut-off answers |
|---|---|---|---|---|---|---|---|---|---|
| openai:gpt-5.5-2026-04-23 | 8 | 75% | 62% | 75% | 75% | 0.78 | 1.40 | 0 | 0 |

## Per task (passes / graded trials, mean partial credit)

| Task | openai:gpt-5.5-2026-04-23 |
|---|---|
| T05_site_outages | 0/1 (0.22) |
| T06_outage_root_cause | 1/1 (1.00) |
| T08_network_availability | 0/1 (0.00) |
| T09_trouble_tickets | 1/1 (1.00) |
| T10_battery_backup | 1/1 (1.00) |
| T11_site_daily_report | 1/1 (1.00) |
| T12_major_incidents | 1/1 (1.00) |
| T13_power_exposure | 1/1 (1.00) |

# Results: run `20261101_170603`

Data guide: definitions. Trials per task requested: 1. Temperature: provider default. Max output tokens: 32000. Repair attempts after a query fails to run: 2. API errors are excluded from scores.

| Model | Graded trials | Pass rate | First-try pass rate | pass@k (tasks) | pass^k (tasks) | Mean partial credit | Cost (USD) | API errors | Cut-off answers |
|---|---|---|---|---|---|---|---|---|---|
| gemini:gemini-3.1-pro-preview | 8 | 88% | 62% | 88% | 88% | 0.92 | 0.33 | 0 | 0 |

## Per task (passes / graded trials, mean partial credit)

| Task | gemini:gemini-3.1-pro-preview |
|---|---|
| T05_site_outages | 1/1 (1.00) |
| T06_outage_root_cause | 1/1 (1.00) |
| T08_network_availability | 1/1 (1.00) |
| T09_trouble_tickets | 1/1 (1.00) |
| T10_battery_backup | 0/1 (0.38) |
| T11_site_daily_report | 1/1 (1.00) |
| T12_major_incidents | 1/1 (1.00) |
| T13_power_exposure | 1/1 (1.00) |

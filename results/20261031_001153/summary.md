# Results: run `20261031_001153`

Trials per task requested: 1. Temperature: provider default. Max output tokens: 16000. Repair attempts after a query fails to run: 2. API errors are excluded from scores.

| Model | Graded trials | Pass rate | First-try pass rate | pass@k (tasks) | pass^k (tasks) | Mean partial credit | Cost (USD) | Adaption credits | API errors |
|---|---|---|---|---|---|---|---|---|---|
| anthropic:claude-sonnet-5-5 | 5 | 80% | 80% | 80% | 80% | 0.92 | 0.02 | 0.000 | 0 |

## Per task (passes / graded trials, mean partial credit)

| Task | anthropic:claude-sonnet-5-5 |
|---|---|
| T05_site_outages | 1/1 (1.00) |
| T06_outage_root_cause | 1/1 (1.00) |
| T08_network_availability | 1/1 (1.00) |
| T09_trouble_tickets | 1/1 (1.00) |
| T10_battery_backup | 0/1 (0.60) |

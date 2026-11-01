# Results: run `final_gemma`

Data guide: definitions. Trials per task requested: 3. Temperature: provider default. Max output tokens: 32000. Repair attempts after a query fails to run: 2. API errors are excluded from scores.

| Model | Graded trials | Pass rate | First-try pass rate | pass@k (tasks) | pass^k (tasks) | Mean partial credit | Cost (USD) | API errors | Cut-off answers |
|---|---|---|---|---|---|---|---|---|---|
| gemini:gemma-4-31b-it | 30 | 53% | 47% | 80% | 10% | 0.76 | 0.00 | 0 | 0 |

## Per task (passes / graded trials, mean partial credit)

| Task | gemini:gemma-4-31b-it |
|---|---|
| T01_voice_kpis | 1/3 (0.92) |
| T05_site_outages | 2/3 (0.74) |
| T06_outage_root_cause | 2/3 (0.94) |
| T07_generator_run_hours | 2/3 (0.96) |
| T08_network_availability | 2/3 (0.67) |
| T09_trouble_tickets | 2/3 (0.97) |
| T10_battery_backup | 3/3 (1.00) |
| T11_site_daily_report | 0/3 (0.38) |
| T12_major_incidents | 0/3 (0.28) |
| T13_power_exposure | 2/3 (0.79) |

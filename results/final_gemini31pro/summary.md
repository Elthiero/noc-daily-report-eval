# Results: run `final_gemini31pro`

Data guide: definitions. Eval fingerprint: 53142634356f. Trials per task requested: 3. Temperature: provider default. Max output tokens: 32000. Repair attempts after a query fails to run: 2. API errors are excluded from scores.

| Model | Graded trials | Pass rate | First-try pass rate | pass@k (tasks) | pass^k (tasks) | Mean partial credit | Cost (USD) | API errors | Cut-off answers |
|---|---|---|---|---|---|---|---|---|---|
| gemini:gemini-3.1-pro-preview | 30 | 90% | 67% | 100% | 80% | 0.90 | 3.48 | 0 | 0 |

## Per task (passes / graded trials, mean partial credit)

| Task | gemini:gemini-3.1-pro-preview |
|---|---|
| T01_voice_kpis | 3/3 (1.00) |
| T05_site_outages | 3/3 (1.00) |
| T06_outage_root_cause | 3/3 (1.00) |
| T07_generator_run_hours | 3/3 (1.00) |
| T08_network_availability | 2/3 (0.67) |
| T09_trouble_tickets | 3/3 (1.00) |
| T10_battery_backup | 3/3 (1.00) |
| T11_site_daily_report | 1/3 (0.33) |
| T12_major_incidents | 3/3 (1.00) |
| T13_power_exposure | 3/3 (1.00) |

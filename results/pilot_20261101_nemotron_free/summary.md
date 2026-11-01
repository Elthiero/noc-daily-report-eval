# Results: run `final_nemotron_free`

Data guide: definitions. Trials per task requested: 3. Temperature: provider default. Max output tokens: 32000. Repair attempts after a query fails to run: 2. API errors are excluded from scores.

| Model | Graded trials | Pass rate | First-try pass rate | pass@k (tasks) | pass^k (tasks) | Mean partial credit | Cost (USD) | API errors | Cut-off answers |
|---|---|---|---|---|---|---|---|---|---|
| nvidia/nemotron-3-ultra-550b-a55b:free | 30 | 30% | 23% | 50% | 10% | 0.71 | 0.00 | 0 | 0 |

## Per task (passes / graded trials, mean partial credit)

| Task | nvidia/nemotron-3-ultra-550b-a55b:free |
|---|---|
| T01_voice_kpis | 1/3 (0.92) |
| T05_site_outages | 0/3 (0.94) |
| T06_outage_root_cause | 3/3 (1.00) |
| T07_generator_run_hours | 2/3 (0.96) |
| T08_network_availability | 0/3 (0.08) |
| T09_trouble_tickets | 2/3 (0.99) |
| T10_battery_backup | 0/3 (0.55) |
| T11_site_daily_report | 0/3 (0.32) |
| T12_major_incidents | 1/3 (0.44) |
| T13_power_exposure | 0/3 (0.92) |

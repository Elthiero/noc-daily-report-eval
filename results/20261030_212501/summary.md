# Results: run `20261030_212501`

Trials per task requested: 1. Temperature: provider default. Max output tokens: 16000. Repair attempts after a query fails to run: 2. API errors are excluded from scores.

| Model | Graded trials | Pass rate | First-try pass rate | pass@k (tasks) | pass^k (tasks) | Mean partial credit | Cost (USD) | API errors |
|---|---|---|---|---|---|---|---|---|
| adaption:glm-5.2 | 5 | 100% | 100% | 100% | 100% | 1.00 | 0.00 | 2 |
| adaption:deepseek-v4-flash | 5 | 100% | 100% | 100% | 100% | 1.00 | 0.00 | 2 |

## Per task (passes / graded trials, mean partial credit)

| Task | adaption:glm-5.2 | adaption:deepseek-v4-flash |
|---|---|---|
| T01_voice_kpis | 1/1 (1.00) | 1/1 (1.00) |
| T02_cell_availability | 1/1 (1.00) | 1/1 (1.00) |
| T03_data_traffic | 1/1 (1.00) | 1/1 (1.00) |
| T04_worst_cells | 1/1 (1.00) | 1/1 (1.00) |
| T05_site_outages | n/a | n/a |
| T06_outage_root_cause | n/a | n/a |
| T07_generator_run_hours | 1/1 (1.00) | 1/1 (1.00) |

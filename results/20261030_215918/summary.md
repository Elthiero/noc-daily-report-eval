# Results: run `20261030_215918`

Trials per task requested: 1. Temperature: provider default. Max output tokens: 16000. Repair attempts after a query fails to run: 2. API errors are excluded from scores.

| Model | Graded trials | Pass rate | First-try pass rate | pass@k (tasks) | pass^k (tasks) | Mean partial credit | Cost (USD) | API errors |
|---|---|---|---|---|---|---|---|---|
| adaption:qwen3.5-397b | 5 | 100% | 100% | 100% | 100% | 1.00 | 0.00 | 5 |
| adaption:glm-5.2 | 6 | 83% | 83% | 83% | 83% | 0.83 | 0.00 | 4 |
| adaption:deepseek-v4-flash | 5 | 100% | 80% | 100% | 100% | 1.00 | 0.00 | 5 |

## Per task (passes / graded trials, mean partial credit)

| Task | adaption:qwen3.5-397b | adaption:glm-5.2 | adaption:deepseek-v4-flash |
|---|---|---|---|
| T01_voice_kpis | 1/1 (1.00) | 1/1 (1.00) | 1/1 (1.00) |
| T02_cell_availability | 1/1 (1.00) | 1/1 (1.00) | 1/1 (1.00) |
| T03_data_traffic | 1/1 (1.00) | 1/1 (1.00) | 1/1 (1.00) |
| T04_worst_cells | 1/1 (1.00) | 1/1 (1.00) | 1/1 (1.00) |
| T05_site_outages | n/a | n/a | n/a |
| T06_outage_root_cause | n/a | 0/1 (0.00) | n/a |
| T07_generator_run_hours | 1/1 (1.00) | 1/1 (1.00) | 1/1 (1.00) |
| T08_network_availability | n/a | n/a | n/a |
| T09_trouble_tickets | n/a | n/a | n/a |
| T10_battery_backup | n/a | n/a | n/a |

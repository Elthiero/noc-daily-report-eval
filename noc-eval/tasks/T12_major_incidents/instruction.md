Write the **major incidents** section of the daily report. The NOC escalates
a major incident when 3 or more sites of the same district are down at the
same time. List every major incident that started on the report day.

Return exactly these columns:

| column | type | notes |
|---|---|---|
| district | VARCHAR | |
| incident_start_utc | TIMESTAMP | in UTC |
| incident_end_utc | TIMESTAMP | in UTC; NULL if the incident has no end |
| max_concurrent_sites | INTEGER | highest count of the district during the incident |
| sites_affected | INTEGER | distinct sites of the district with an outage active at some time during the incident |

One row per incident. Row order does not matter.

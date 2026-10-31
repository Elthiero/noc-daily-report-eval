Write the **major incidents** section of the daily report. The NOC escalates
a major incident when 3 or more sites of the same district are down at the
same time.

Using the alarm rules L1 to L3 and the major incident rules M1 to M3, list
every major incident of the report day.

Return exactly these columns:

| column | type | notes |
|---|---|---|
| district | VARCHAR | |
| incident_start_utc | TIMESTAMP | when the count of sites down reached 3 or more, in UTC |
| incident_end_utc | TIMESTAMP | when it fell below 3, in UTC; NULL if it never did |
| max_concurrent_sites | INTEGER | highest number of the district's sites down at the same time during the incident |
| sites_affected | INTEGER | distinct sites of the district with an outage overlapping the incident period [start, end) |

One row per incident. Row order does not matter.

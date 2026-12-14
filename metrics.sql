-- One row from the reporting-carrier file is one reported flight record.
-- Codeshares are not combined with a separate marketing-carrier file.
CREATE VIEW classified AS
SELECT *,
  CASE WHEN cancelled = 1 THEN 'cancelled'
       WHEN diverted = 1 THEN 'diverted'
       WHEN cancelled = 0 AND diverted = 0 AND arr15 = 1 THEN 'late'
       WHEN cancelled = 0 AND diverted = 0 AND arr15 = 0 THEN 'on_time'
       ELSE 'unknown' END AS outcome,
  CASE WHEN dep_hhmm BETWEEN 0 AND 599 THEN '00:00–05:59'
       WHEN dep_hhmm BETWEEN 600 AND 1159 THEN '06:00–11:59'
       WHEN dep_hhmm BETWEEN 1200 AND 1759 THEN '12:00–17:59'
       WHEN dep_hhmm BETWEEN 1800 AND 2359 OR dep_hhmm=2400 THEN '18:00–24:00'
       ELSE 'unknown' END AS time_band
FROM flights;
CREATE VIEW slices AS
SELECT 'all' kind, 'all' segment, outcome FROM classified
UNION ALL SELECT 'month', substr(flight_date,1,7), outcome FROM classified
UNION ALL SELECT 'origin', origin, outcome FROM classified
UNION ALL SELECT 'scheduled_departure_local', time_band, outcome FROM classified
UNION ALL SELECT 'route', origin||' → '||dest, outcome FROM classified;
CREATE VIEW kpis AS
WITH totals AS (
 SELECT kind, segment, count(*) AS scheduled,
  sum(outcome='cancelled') AS cancelled, sum(outcome='diverted') AS diverted,
  sum(outcome='late') AS late, sum(outcome='on_time') AS on_time,
  sum(outcome='unknown') AS unknown
 FROM slices GROUP BY kind,segment)
SELECT *, scheduled-unknown AS known,
  1.0*late/nullif(late+on_time,0) AS arrival_delay_rate_completed,
  1.0*(late+cancelled+diverted)/nullif(scheduled-unknown,0) AS disruption_rate_known
FROM totals;

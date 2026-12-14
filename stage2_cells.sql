-- Use local scheduled departure time and local flight date, never actual times.
-- Query nested in Python so candidate band schemes share one grouping definition.
WITH selected AS (
 SELECT origin_id, origin,
        CASE WHEN strftime('%w',flight_date) IN ('0','6') THEN 'weekend' ELSE 'weekday' END day_type,
        {band} AS departure_band,
        outcome
 FROM classified
)
SELECT origin_id, min(origin) code, count(DISTINCT origin) code_count, day_type, departure_band,
       count(*) total, sum(outcome<>'unknown') known,
       sum(outcome IN ('cancelled','diverted','late')) disrupted,
       sum(outcome='unknown') unknown
FROM selected
GROUP BY origin_id, day_type, departure_band
ORDER BY origin_id, day_type, departure_band


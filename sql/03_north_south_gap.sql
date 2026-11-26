-- How much colder is International Falls than the Twin Cities, hour by hour?
WITH hourly AS (
    SELECT date_trunc('hour', observed_at) AS hr, city, avg(temperature_f) AS temp_f
    FROM curated_weather
    WHERE city IN ('International Falls', 'Minneapolis')
    GROUP BY 1, 2
)
SELECT
    n.hr,
    round(m.temp_f, 1)            AS minneapolis_f,
    round(n.temp_f, 1)            AS international_falls_f,
    round(m.temp_f - n.temp_f, 1) AS gap_f
FROM hourly n
JOIN hourly m ON m.hr = n.hr AND m.city = 'Minneapolis'
WHERE n.city = 'International Falls'
ORDER BY n.hr DESC;

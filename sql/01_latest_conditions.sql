-- Latest reading for every city (works on today's raw data, no waiting for compaction)
SELECT city, temperature_f, feels_like_f, wind_mph, wind_gust_mph, snowfall_in, observed_at
FROM (
    SELECT *, row_number() OVER (PARTITION BY city ORDER BY observed_at DESC) AS rn
    FROM raw_weather
    WHERE dt >= date_format(current_date - interval '1' day, '%Y-%m-%d')
)
WHERE rn = 1
ORDER BY temperature_f;

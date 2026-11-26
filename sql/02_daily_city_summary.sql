-- Daily highs, lows, wind and snow per city (curated Parquet)
SELECT
    dt,
    city,
    round(min(temperature_f), 1)  AS low_f,
    round(max(temperature_f), 1)  AS high_f,
    round(min(feels_like_f), 1)   AS coldest_feels_like_f,
    round(max(wind_gust_mph), 1)  AS max_gust_mph,
    round(sum(snowfall_in), 2)    AS snowfall_in,
    count(*)                      AS readings
FROM curated_weather
GROUP BY dt, city
ORDER BY dt DESC, low_f;

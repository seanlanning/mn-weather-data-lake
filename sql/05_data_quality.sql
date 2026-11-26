-- Pipeline health: did every hourly run land, and for every city?
SELECT
    dt,
    count(DISTINCT "$path")                     AS files,          -- expect 24 per full day
    count(*)                                    AS rows,           -- expect 24 x 10 cities = 240
    count(DISTINCT city)                        AS cities,
    count_if(temperature_f IS NULL)             AS missing_temps
FROM raw_weather
WHERE dt >= date_format(current_date - interval '7' day, '%Y-%m-%d')
GROUP BY dt
ORDER BY dt DESC;

-- NWS alerts issued for Minnesota, by type and severity (deduplicated)
SELECT
    event,
    severity,
    count(*)                    AS alerts,
    min(effective)              AS first_effective,
    max(expires)                AS last_expires
FROM curated_alerts
GROUP BY event, severity
ORDER BY alerts DESC;

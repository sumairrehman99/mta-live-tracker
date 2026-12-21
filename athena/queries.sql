-- Updates and distinct trips per route for one day
SELECT
    route_id,
    count(*)                 AS updates,
    count(DISTINCT trip_id)  AS trips
FROM mta_archive.arrivals
WHERE dt = '2026-12-21'
GROUP BY route_id
ORDER BY updates DESC;


-- Busiest stops today (UTC date)
SELECT
    stop_id,
    count(*) AS updates
FROM mta_archive.arrivals
WHERE dt = cast(current_date AS varchar)
GROUP BY stop_id
ORDER BY updates DESC
LIMIT 10;


-- Messages archived per hour (a simple pipeline health check)
SELECT
    dt,
    hour,
    count(*) AS messages
FROM mta_archive.arrivals
WHERE dt >= '2026-12-21'
GROUP BY dt, hour
ORDER BY dt, hour;
CREATE DATABASE IF NOT EXISTS mta_archive;

CREATE EXTERNAL TABLE IF NOT EXISTS mta_archive.arrivals (
    route_id      string,
    trip_id       string,
    stop_id       string,
    arrival_time  timestamp,
    received_at   timestamp
)
PARTITIONED BY (
    dt    string,
    hour  string
)
STORED AS PARQUET
LOCATION 's3://sumair-mta-archive-2026/arrivals/'
TBLPROPERTIES (
    'projection.enabled' = 'true',

    'projection.dt.type' = 'date',
    'projection.dt.format' = 'yyyy-MM-dd',
    'projection.dt.range' = '2026-12-21,NOW',
    'projection.dt.interval' = '1',
    'projection.dt.interval.unit' = 'DAYS',

    'projection.hour.type' = 'enum',
    'projection.hour.values' = '00,01,02,03,04,05,06,07,08,09,10,11,12,13,14,15,16,17,18,19,20,21,22,23',

    'storage.location.template' = 's3://sumair-mta-archive-2026/arrivals/dt=${dt}/hour=${hour}/'
);


CREATE EXTERNAL TABLE IF NOT EXISTS mta_archive.daily_route_summary (
    route_id    string,
    updates     bigint,
    trips       bigint,
    stops       bigint,
    first_seen  timestamp,
    last_seen   timestamp
)
PARTITIONED BY (
    dt  string
)
STORED AS PARQUET
LOCATION 's3://sumair-mta-archive-2026/summaries/daily_route_summary/'
TBLPROPERTIES (
    'projection.enabled' = 'true',
    'projection.dt.type' = 'date',
    'projection.dt.format' = 'yyyy-MM-dd',
    'projection.dt.range' = '2026-12-21,NOW',
    'projection.dt.interval' = '1',
    'projection.dt.interval.unit' = 'DAYS',
    'storage.location.template' = 's3://sumair-mta-archive-2026/summaries/daily_route_summary/dt=${dt}/'
);

CREATE EXTERNAL TABLE IF NOT EXISTS mta_archive.daily_accuracy (
    route_id             string,
    arrivals             bigint,
    pct_over_2_min_late  double,
    pct_over_5_min_late  double,
    hours_covered        int
)
PARTITIONED BY (
    dt  string
)
STORED AS PARQUET
LOCATION 's3://sumair-mta-archive-2026/summaries/daily_accuracy/'
TBLPROPERTIES (
    'projection.enabled' = 'true',
    'projection.dt.type' = 'date',
    'projection.dt.format' = 'yyyy-MM-dd',
    'projection.dt.range' = '2026-12-21,NOW',
    'projection.dt.interval' = '1',
    'projection.dt.interval.unit' = 'DAYS',
    'storage.location.template' = 's3://sumair-mta-archive-2026/summaries/daily_accuracy/dt=${dt}/'
);
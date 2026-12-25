from datetime import datetime, timedelta, timezone

import pytest

# Skip these tests on machines without Spark
pytest.importorskip("pyspark")

from pyspark.sql import SparkSession  # noqa: E402

from spark.wait_times import (  # noqa: E402
    build_wait_times,
    drop_rare_connections,
    summarize,
)


START = datetime(2026, 12, 21, 15, 0, tzinfo=timezone.utc)
COLUMNS = ["dt", "route_id", "from_station", "to_station", "arrived_at", "ny_hour"]


def make_rides(route, minutes):
    return [
        ("2026-12-21", route, "127", "128", START + timedelta(minutes=minute), 10)
        for minute in minutes
    ]


@pytest.fixture(scope="module")
def spark():
    session = (
        SparkSession.builder
        .master("local[1]")
        .appName("tests")
        .config("spark.sql.shuffle.partitions", "1")
        .getOrCreate()
    )
    # Another test file may have started Spark already
    session.conf.set("spark.sql.session.timeZone", "UTC")
    yield session
    session.stop()


def get_waits(spark, rows):
    return build_wait_times(spark.createDataFrame(rows, COLUMNS))


def test_measures_gaps_on_each_line(spark):
    rows = make_rides("1", [0, 4, 8]) + make_rides("2", [1, 6])
    waits = get_waits(spark, rows).orderBy("route_id", "arrived_at").collect()

    assert [(wait["route_id"], wait["gap_seconds"]) for wait in waits] == [
        ("1", 240),
        ("1", 240),
        ("2", 300),
    ]


def test_outage_is_not_counted_as_a_wait(spark):
    # Nothing arrives for an hour because the archiver was off
    waits = get_waits(spark, make_rides("1", [0, 4, 64, 68])).collect()

    assert [wait["gap_seconds"] for wait in waits] == [240, 240]


def test_uneven_trains_mean_longer_waits(spark):
    # Other trains keep running, so the long gap on the 1 is real
    rows = make_rides("1", [0, 2, 12]) + make_rides("2", range(0, 13, 2))
    summary = summarize(get_waits(spark, rows)).where("route_id = '1'").first()

    # The average gap is 6 minutes, but the average wait is more than 3
    assert summary["average_wait"] == 4.3


def test_rare_connections_are_dropped(spark):
    rows = make_rides("1", range(0, 100, 5)) + make_rides("W", [0, 50])
    rides = drop_rare_connections(spark.createDataFrame(rows, COLUMNS))

    assert [row["route_id"] for row in rides.select("route_id").distinct().collect()] == ["1"]
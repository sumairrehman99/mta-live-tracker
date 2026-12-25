from datetime import datetime, timedelta, timezone

import pytest

# Skip these tests on machines without Spark
pytest.importorskip("pyspark")

from pyspark.sql import SparkSession  # noqa: E402

from spark.ride_times import build_ride_times  # noqa: E402


START = datetime(2026, 12, 21, 15, 0, tzinfo=timezone.utc)
COLUMNS = ["dt", "route_id", "trip_id", "stop_id", "arrival_time", "received_at"]


def make_stop(stop_id, minutes, last_seen=None):
    # The train is shown every 30 seconds until it arrives
    arrival = START + timedelta(minutes=minutes)
    end = arrival if last_seen is None else START + timedelta(minutes=last_seen)

    rows = []
    now = START

    while now <= end:
        rows.append(("2026-12-21", "1", "trip_1", stop_id, arrival, now))
        now += timedelta(seconds=30)

    return rows


@pytest.fixture(scope="module")
def spark():
    session = (
        SparkSession.builder
        .master("local[1]")
        .appName("tests")
        .config("spark.sql.shuffle.partitions", "1")
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )
    # Another test file may have started Spark already
    session.conf.set("spark.sql.session.timeZone", "UTC")
    yield session
    session.stop()


def get_rides(spark, rows):
    arrivals = spark.createDataFrame(rows, COLUMNS)
    rides = build_ride_times(arrivals).orderBy("arrived_at").collect()

    return [(ride["from_station"], ride["to_station"], ride["seconds"]) for ride in rides]


def test_measures_time_between_stops(spark):
    rows = make_stop("127S", 5) + make_stop("128S", 7) + make_stop("129S", 10)

    assert get_rides(spark, rows) == [("127", "128", 120), ("128", "129", 180)]


def test_lost_stop_does_not_look_like_an_express(spark):
    # The middle stop vanishes long before the train gets there
    rows = make_stop("127S", 5) + make_stop("128S", 7, last_seen=1) + make_stop("129S", 10)

    assert get_rides(spark, rows) == []


def test_hour_is_new_york_time(spark):
    rows = make_stop("127S", 5) + make_stop("128S", 7)
    arrivals = spark.createDataFrame(rows, COLUMNS)

    # 3 pm UTC is 10 am in New York in December
    assert build_ride_times(arrivals).first()["ny_hour"] == 10
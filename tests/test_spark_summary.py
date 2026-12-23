from datetime import datetime

import pytest

# Skip these tests on machines without Spark
pytest.importorskip("pyspark")

from pyspark.sql import SparkSession  # noqa: E402

from spark.daily_route_summary import build_daily_route_summary  # noqa: E402


@pytest.fixture(scope="module")
def summary():
    spark = (
        SparkSession.builder
        .master("local[1]")
        .appName("tests")
        .getOrCreate()
    )

    columns = ["dt", "route_id", "trip_id", "stop_id", "received_at"]
    rows = [
        ("2026-12-21", "A", "trip_1", "A27N", datetime(2026, 12, 21, 14, 0)),
        ("2026-12-21", "A", "trip_1", "A27N", datetime(2026, 12, 21, 14, 1)),
        ("2026-12-21", "A", "trip_2", "A28N", datetime(2026, 12, 21, 15, 0)),
        ("2026-12-21", "L", "trip_3", "L08S", datetime(2026, 12, 21, 16, 0)),
    ]
    arrivals = spark.createDataFrame(rows, columns)

    result = build_daily_route_summary(arrivals).collect()
    yield {row["route_id"]: row for row in result}

    spark.stop()


def test_one_row_per_route(summary):
    assert set(summary) == {"A", "L"}


def test_counts_updates_trips_and_stops(summary):
    assert summary["A"]["updates"] == 3
    assert summary["A"]["trips"] == 2
    assert summary["A"]["stops"] == 2


def test_first_and_last_seen(summary):
    assert summary["A"]["first_seen"] == datetime(2026, 12, 21, 14, 0)
    assert summary["A"]["last_seen"] == datetime(2026, 12, 21, 15, 0)
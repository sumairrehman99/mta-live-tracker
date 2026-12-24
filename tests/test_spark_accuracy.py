from datetime import datetime, timedelta

import pytest

# Skip these tests on machines without Spark
pytest.importorskip("pyspark")

from pyspark.sql import SparkSession  # noqa: E402

from spark.daily_accuracy import build_daily_accuracy  # noqa: E402


START = datetime(2026, 12, 21, 15, 0)
COLUMNS = ["dt", "route_id", "trip_id", "stop_id", "arrival_time", "received_at"]


def make_train(trip_id, late=0, stuck=0, disappears=False):
    # First shown 10 minutes away, then updated every 30 seconds
    first_prediction = START + timedelta(minutes=10)
    arrival = first_prediction + timedelta(minutes=late)
    end = arrival + timedelta(minutes=stuck)

    if disappears:
        end = START + timedelta(minutes=5)

    rows = []
    now = START

    while now <= end:
        shown = first_prediction if now == START else arrival

        # A stuck clock always says the train is 50 seconds away
        if stuck and now > arrival - timedelta(seconds=50):
            shown = now + timedelta(seconds=50)

        rows.append(("2026-12-21", "A", trip_id, "A27N", shown, now))
        now += timedelta(seconds=30)

    return rows


@pytest.fixture(scope="module")
def spark():
    session = (
        SparkSession.builder
        .master("local[1]")
        .appName("tests")
        .config("spark.sql.shuffle.partitions", "1")
        .getOrCreate()
    )
    yield session
    session.stop()


def get_accuracy(spark, rows):
    arrivals = spark.createDataFrame(rows, COLUMNS)
    return build_daily_accuracy(arrivals).collect()


def test_counts_late_trains(spark):
    rows = (
        make_train("on_time")
        + make_train("one_late", late=1)
        + make_train("three_late", late=3)
        + make_train("six_late", late=6)
    )

    result = get_accuracy(spark, rows)

    assert len(result) == 1
    assert result[0]["arrivals"] == 4
    assert result[0]["pct_over_2_min_late"] == 50.0
    assert result[0]["pct_over_5_min_late"] == 25.0


def test_stuck_clock_is_not_counted_as_late(spark):
    result = get_accuracy(spark, make_train("stuck", stuck=4))

    assert result[0]["arrivals"] == 1
    assert result[0]["pct_over_2_min_late"] == 0.0


def test_train_that_disappears_is_left_out(spark):
    result = get_accuracy(spark, make_train("gone", disappears=True))

    assert result == []
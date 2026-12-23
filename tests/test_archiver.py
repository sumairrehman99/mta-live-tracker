import io
from datetime import datetime, timezone

import boto3
import pandas as pd
from moto import mock_aws

from archiver.archiver import build_key, write_batch


def make_rows():
    return [
        {
            "route_id": "A",
            "trip_id": "trip_1",
            "stop_id": "A27N",
            "arrival_time": "2026-12-21T09:10:00-05:00",
            "received_at": "2026-12-21T14:05:00+00:00",
        },
        {
            "route_id": "L",
            "trip_id": "trip_2",
            "stop_id": "L08S",
            "arrival_time": "2026-12-21T09:12:00-05:00",
            "received_at": "2026-12-21T14:05:01+00:00",
        },
    ]


def test_build_key_uses_date_and_hour_folders():
    now = datetime(2026, 12, 21, 9, 5, tzinfo=timezone.utc)

    key = build_key(now)

    assert key.startswith("arrivals/dt=2026-12-21/hour=09/")
    assert key.endswith(".parquet")


@mock_aws
def test_write_batch_writes_parquet_to_s3():
    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket="test-bucket")

    now = datetime(2026, 12, 21, 14, 5, tzinfo=timezone.utc)
    key = write_batch(s3, "test-bucket", make_rows(), now)

    body = s3.get_object(Bucket="test-bucket", Key=key)["Body"].read()
    df = pd.read_parquet(io.BytesIO(body))

    assert len(df) == 2
    assert list(df.columns) == ["route_id", "trip_id", "stop_id", "arrival_time", "received_at"]
    assert df["route_id"].tolist() == ["A", "L"]


@mock_aws
def test_arrival_time_is_stored_as_utc_timestamp():
    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket="test-bucket")

    now = datetime(2026, 12, 21, 14, 5, tzinfo=timezone.utc)
    key = write_batch(s3, "test-bucket", make_rows(), now)

    body = s3.get_object(Bucket="test-bucket", Key=key)["Body"].read()
    df = pd.read_parquet(io.BytesIO(body))

    # 09:10 in New York is 14:10 UTC
    assert df["arrival_time"].iloc[0].hour == 14
    assert str(df["arrival_time"].dt.tz) == "UTC"

@mock_aws
def test_write_batch_handles_times_with_and_without_decimals():
    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket="test-bucket")

    rows = make_rows()
    rows[0]["received_at"] = "2026-12-21T14:05:00.123000+00:00"

    now = datetime(2026, 12, 21, 14, 5, tzinfo=timezone.utc)
    key = write_batch(s3, "test-bucket", rows, now)

    assert key.endswith(".parquet")
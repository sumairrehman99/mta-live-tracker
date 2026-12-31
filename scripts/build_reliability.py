import io
import json
import os

import boto3
import numpy as np
import pandas as pd

from app.periods import NAMES, NEW_YORK, get_period


BUCKET = os.getenv("ARCHIVE_BUCKET")

# Skip connections with too few trains to say anything useful
MIN_TRAINS = 20

# Every 5th percentile, from the fastest time to the slowest
PERCENTILES = np.arange(0, 101, 5)
SAMPLES = 5000

s3 = boto3.client("s3", region_name="us-east-1")
rng = np.random.default_rng(1)


def load_table(name):
    tables = []
    pages = s3.get_paginator("list_objects_v2").paginate(
        Bucket=BUCKET,
        Prefix=f"summaries/{name}/dt=",
    )

    for page in pages:
        for item in page.get("Contents", []):
            if not item["Key"].endswith(".parquet"):
                continue

            body = s3.get_object(Bucket=BUCKET, Key=item["Key"])["Body"].read()
            tables.append(pd.read_parquet(io.BytesIO(body)))

    return add_period(pd.concat(tables))


def add_period(rows):
    # The files use UTC, but the subway runs on New York time
    hours = pd.to_datetime(rows["arrived_at"], utc=True).dt.tz_convert(NEW_YORK).dt.floor("h")
    periods = {hour: get_period(hour) for hour in hours.unique()}

    return rows.assign(day=hours.dt.strftime("%Y-%m-%d"), period=hours.map(periods))


def get_percentiles(seconds):
    return [round(value / 60, 2) for value in np.percentile(seconds, PERCENTILES)]


def sample_waits(gaps):
    # Riders are more likely to turn up in a long gap, at any point during it
    chances = gaps / gaps.sum()
    chosen = rng.choice(gaps, size=SAMPLES, p=chances)
    return chosen * rng.random(SAMPLES)


def summarize(rows, column, prepare=None):
    result = {}

    for connection, group in rows.groupby(["route_id", "from_station", "to_station"]):
        if len(group) < MIN_TRAINS:
            continue

        values = group[column].to_numpy(dtype=float)

        if prepare:
            values = prepare(values)

        result["|".join(connection)] = get_percentiles(values)

    return result


def main():
    rides = load_table("ride_times")
    gaps = load_table("wait_times")

    reliability = {}

    for period in NAMES:
        period_rides = rides[rides["period"] == period]
        period_gaps = gaps[gaps["period"] == period]

        reliability[period] = {
            "days": sorted(period_rides["day"].unique()),
            "rides": summarize(period_rides, "seconds"),
            "waits": summarize(period_gaps, "gap_seconds", sample_waits),
        }

    with open("data/reliability.json", "w") as f:
        json.dump(reliability, f)

    for period, data in reliability.items():
        print(
            f"{period}: {len(data['days'])} days, "
            f"{len(data['rides'])} rides, {len(data['waits'])} waits",
            flush=True,
        )


if __name__ == "__main__":
    main()
import io
import json
import os

import boto3
import numpy as np
import pandas as pd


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
            table = pd.read_parquet(io.BytesIO(body))
            # The day is in the folder name, such as dt=2026-12-23
            table["dt"] = item["Key"].split("dt=")[1][:10]
            tables.append(table)

    rows = pd.concat(tables)

    # Weekdays from 7 am to 9 pm, the same hours the trip planner uses
    weekday = pd.to_datetime(rows["dt"]).dt.dayofweek < 5
    return rows[weekday & rows["ny_hour"].between(7, 20)]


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

    reliability = {
        "days": sorted(rides["dt"].unique()),
        "rides": summarize(rides, "seconds"),
        "waits": summarize(gaps, "gap_seconds", sample_waits),
    }

    with open("data/reliability.json", "w") as f:
        json.dump(reliability, f)

    print(f"Days: {', '.join(reliability['days'])}", flush=True)
    print(f"Rides: {len(reliability['rides'])}", flush=True)
    print(f"Waits: {len(reliability['waits'])}", flush=True)


if __name__ == "__main__":
    main()
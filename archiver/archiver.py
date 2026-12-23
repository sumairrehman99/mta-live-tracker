import io
import json
import os
import time
import uuid
from datetime import datetime, timezone

import boto3
import pandas as pd
from confluent_kafka import Consumer


BUCKET = os.getenv("ARCHIVE_BUCKET")
REGION = os.getenv("AWS_REGION", "us-east-1")
TOPIC = "train-updates"

# Write a file every 5 minutes, or sooner if the batch gets big
FLUSH_SECONDS = int(os.getenv("ARCHIVE_FLUSH_SECONDS", "300"))
MAX_ROWS = 200000

COLUMNS = ["route_id", "trip_id", "stop_id", "arrival_time", "received_at"]


def build_key(now):
    return (
        f"arrivals/dt={now:%Y-%m-%d}/hour={now:%H}/"
        f"arrivals_{now:%Y%m%dT%H%M%S}_{uuid.uuid4().hex[:8]}.parquet"
    )


def write_batch(s3, bucket, rows, now):
    df = pd.DataFrame(rows)[COLUMNS]

    df["arrival_time"] = pd.to_datetime(df["arrival_time"], utc=True, format="ISO8601")
    df["received_at"] = pd.to_datetime(df["received_at"], utc=True, format="ISO8601")

    buffer = io.BytesIO()
    df.to_parquet(
        buffer,
        index=False,
        coerce_timestamps="ms",
        allow_truncated_timestamps=True,
    )

    key = build_key(now)
    s3.put_object(Bucket=bucket, Key=key, Body=buffer.getvalue())

    return key


def main():
    consumer = Consumer({
        "bootstrap.servers": os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"),
        "group.id": "mta-archiver",
        "auto.offset.reset": "latest",
        "enable.auto.commit": False,
    })
    consumer.subscribe([TOPIC])

    s3 = boto3.client("s3", region_name=REGION)

    rows = []
    last_flush = time.time()

    print(f"Archiving {TOPIC} to s3://{BUCKET}/arrivals/", flush=True)

    try:
        while True:
            msg = consumer.poll(1.0)

            if msg is not None:
                if msg.error():
                    print(msg.error(), flush=True)
                else:
                    arrival = json.loads(msg.value().decode("utf-8"))
                    sent_at = msg.timestamp()[1] / 1000
                    arrival["received_at"] = datetime.fromtimestamp(sent_at, timezone.utc).isoformat()
                    rows.append(arrival)

            time_to_flush = time.time() - last_flush >= FLUSH_SECONDS

            if not rows or not (time_to_flush or len(rows) >= MAX_ROWS):
                continue

            try:
                key = write_batch(s3, BUCKET, rows, datetime.now(timezone.utc))
            except Exception as e:
                # Keep the rows and try again on the next flush
                print(f"S3 write failed, will retry: {e}", flush=True)
                last_flush = time.time()
                continue

            # Only mark messages as done once they are safely in S3
            consumer.commit(asynchronous=False)

            print(f"Wrote {len(rows)} rows to s3://{BUCKET}/{key}", flush=True)

            rows = []
            last_flush = time.time()

    except KeyboardInterrupt:
        pass

    finally:
        consumer.close()


if __name__ == "__main__":
    main()
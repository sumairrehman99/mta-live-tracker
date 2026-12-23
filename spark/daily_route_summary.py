import os
from datetime import datetime, timedelta, timezone

from pyspark.sql import SparkSession
from pyspark.sql import functions as F


BUCKET = os.getenv("ARCHIVE_BUCKET")


def get_run_date():
    run_date = os.getenv("RUN_DATE")

    if run_date:
        return run_date

    # Default to yesterday in UTC, the last full day of data
    yesterday = datetime.now(timezone.utc) - timedelta(days=1)
    return yesterday.strftime("%Y-%m-%d")


def build_daily_route_summary(arrivals):
    return (
        arrivals
        .groupBy("dt", "route_id")
        .agg(
            F.count("*").alias("updates"),
            F.countDistinct("trip_id").alias("trips"),
            F.countDistinct("stop_id").alias("stops"),
            F.min("received_at").alias("first_seen"),
            F.max("received_at").alias("last_seen"),
        )
    )


def main():
    run_date = get_run_date()
    source = f"s3a://{BUCKET}/arrivals/"
    target = f"s3a://{BUCKET}/summaries/daily_route_summary/"

    spark = (
        SparkSession.builder
        .appName("mta-daily-route-summary")
        .config("spark.sql.session.timeZone", "UTC")
        # Rerunning a day replaces only that day's folder
        .config("spark.sql.sources.partitionOverwriteMode", "dynamic")
        .getOrCreate()
    )

    print(f"Reading {source}dt={run_date}/", flush=True)

    arrivals = (
        spark.read
        .option("basePath", source)
        .parquet(f"{source}dt={run_date}/")
    )

    # Keep the result in memory so it isn't calculated twice
    summary = build_daily_route_summary(arrivals).cache()

    (
        summary
        .coalesce(1)
        .write
        .mode("overwrite")
        .partitionBy("dt")
        .parquet(target)
    )

    print(f"Wrote {summary.count()} routes for {run_date} to {target}", flush=True)

    spark.stop()


if __name__ == "__main__":
    main()
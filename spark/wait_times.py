import os
from datetime import datetime, timedelta, timezone

from pyspark.sql import SparkSession, Window
from pyspark.sql import functions as F


BUCKET = os.getenv("ARCHIVE_BUCKET")

# If no train arrives anywhere for this long, the archiver was off
OUTAGE_SECONDS = 5 * 60

# A gap this long means the line stopped running, such as overnight
MAX_GAP_SECONDS = 60 * 60

# Skip connections that only a few unusual trains make
MIN_TRAINS = 20


def get_run_date():
    run_date = os.getenv("RUN_DATE")

    if run_date:
        return run_date

    # Default to yesterday in UTC, the last full day of data
    yesterday = datetime.now(timezone.utc) - timedelta(days=1)
    return yesterday.strftime("%Y-%m-%d")


def seconds_between(start, end):
    return F.expr(f"(unix_millis({end}) - unix_millis({start})) div 1000")


def drop_rare_connections(rides):
    connection = Window.partitionBy("dt", "route_id", "from_station", "to_station")

    return (
        rides
        .withColumn("trains", F.count("*").over(connection))
        .where(F.col("trains") >= MIN_TRAINS)
        .drop("trains")
    )


def find_recordings(rides):
    # Number each stretch of time that has no outage in it
    in_order = Window.partitionBy("dt").orderBy("minute")

    return (
        rides
        .select("dt", F.date_trunc("minute", "arrived_at").alias("minute"))
        .distinct()
        .withColumn("previous_minute", F.lag("minute").over(in_order))
        .withColumn("quiet_seconds", seconds_between("previous_minute", "minute"))
        .withColumn(
            "after_outage",
            F.when(F.col("quiet_seconds") > OUTAGE_SECONDS, 1).otherwise(0),
        )
        .withColumn("recording", F.sum("after_outage").over(in_order))
        .select("dt", "minute", "recording")
    )


def build_wait_times(rides):
    # Trains on the same line leaving the same station for the same next stop
    same_platform = (
        Window
        .partitionBy("dt", "recording", "route_id", "from_station", "to_station")
        .orderBy("arrived_at")
    )

    return (
        rides
        .withColumn("minute", F.date_trunc("minute", "arrived_at"))
        .join(F.broadcast(find_recordings(rides)), ["dt", "minute"])
        .withColumn("next_train_at", F.lead("arrived_at").over(same_platform))
        .withColumn("gap_seconds", seconds_between("arrived_at", "next_train_at"))
        .where((F.col("gap_seconds") > 0) & (F.col("gap_seconds") <= MAX_GAP_SECONDS))
        .select(
            "dt",
            "route_id",
            "from_station",
            "to_station",
            "arrived_at",
            "ny_hour",
            "gap_seconds",
        )
    )


def summarize(waits):
    # Riders are more likely to turn up during a long gap than a short one,
    # so the average wait is more than half the average gap
    average_wait = F.expr("sum(gap_seconds * gap_seconds) / (2 * sum(gap_seconds)) / 60")

    return (
        waits
        .groupBy("route_id")
        .agg(
            F.count("*").alias("gaps"),
            F.round(F.percentile_approx("gap_seconds", 0.5) / 60, 1).alias("usual_gap"),
            F.round(F.percentile_approx("gap_seconds", 0.9) / 60, 1).alias("long_gap"),
            F.round(average_wait, 1).alias("average_wait"),
        )
    )


def main():
    run_date = get_run_date()
    source = f"s3a://{BUCKET}/summaries/ride_times/"
    target = f"s3a://{BUCKET}/summaries/wait_times/"

    spark = (
        SparkSession.builder
        .appName("mta-wait-times")
        .config("spark.sql.session.timeZone", "UTC")
        # Rerunning a day replaces only that day's folder
        .config("spark.sql.sources.partitionOverwriteMode", "dynamic")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")

    print(f"Reading {source}dt={run_date}/", flush=True)

    rides = (
        spark.read
        .option("basePath", source)
        .parquet(f"{source}dt={run_date}/")
    )

    waits = build_wait_times(drop_rare_connections(rides)).cache()

    (
        waits
        .coalesce(1)
        .write
        .mode("overwrite")
        .partitionBy("dt")
        .parquet(target)
    )

    recordings = find_recordings(rides).agg(F.max("recording")).first()[0]
    print(f"Outages skipped: {recordings}", flush=True)

    # 7 am to 9 pm in New York, the same hours the trip planner uses
    daytime = waits.where("ny_hour BETWEEN 7 AND 20")
    summarize(daytime).orderBy("average_wait").show(50, truncate=False)
    print(f"Wrote {waits.count()} gaps for {run_date} to {target}", flush=True)

    spark.stop()


if __name__ == "__main__":
    main()
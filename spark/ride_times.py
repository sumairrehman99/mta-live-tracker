import os
from datetime import datetime, timedelta, timezone

from pyspark.sql import SparkSession, Window
from pyspark.sql import functions as F


BUCKET = os.getenv("ARCHIVE_BUCKET")

# Anything longer than this is a tracking problem, not a train ride
MAX_SECONDS = 30 * 60


def get_run_date():
    run_date = os.getenv("RUN_DATE")

    if run_date:
        return run_date

    # Default to yesterday in UTC, the last full day of data
    yesterday = datetime.now(timezone.utc) - timedelta(days=1)
    return yesterday.strftime("%Y-%m-%d")


def seconds_between(start, end):
    return F.expr(f"(unix_millis({end}) - unix_millis({start})) div 1000")


def build_stops(arrivals):
    # The last time shown before a train disappears is the best guess of when it arrived
    return (
        arrivals
        # Trip IDs repeat every day, so keep each service day separate
        .withColumn("service_day", F.expr("to_date(arrival_time - INTERVAL 8 HOURS)"))
        .groupBy("dt", "route_id", "trip_id", "service_day", "stop_id")
        .agg(
            F.max_by("arrival_time", "received_at").alias("arrived_at"),
            F.max("received_at").alias("last_seen"),
        )
        # False for trains we lost track of before they arrived
        .withColumn("tracked", F.abs(seconds_between("last_seen", "arrived_at")) <= 120)
        # Platforms end in N or S, so removing that letter leaves the station
        .withColumn("station", F.expr("left(stop_id, length(stop_id) - 1)"))
    )


def build_ride_times(arrivals):
    train = (
        Window
        .partitionBy("dt", "route_id", "trip_id", "service_day")
        .orderBy("arrived_at")
    )

    # Match each stop to the next one before removing untracked stops,
    # otherwise a missing stop would look like an express train
    rides = (
        build_stops(arrivals)
        .withColumn("to_station", F.lead("station").over(train))
        .withColumn("next_arrived_at", F.lead("arrived_at").over(train))
        .withColumn("next_tracked", F.lead("tracked").over(train))
        .where("tracked AND next_tracked")
        .withColumn("seconds", seconds_between("arrived_at", "next_arrived_at"))
        .where((F.col("seconds") > 0) & (F.col("seconds") <= MAX_SECONDS))
    )

    return rides.select(
        "dt",
        "route_id",
        "trip_id",
        F.col("station").alias("from_station"),
        "to_station",
        "arrived_at",
        F.hour(F.from_utc_timestamp("arrived_at", "America/New_York")).alias("ny_hour"),
        "seconds",
    )


def summarize(rides):
    return (
        rides
        .groupBy("route_id", "from_station", "to_station")
        .agg(
            F.count("*").alias("trains"),
            F.round(F.percentile_approx("seconds", 0.5) / 60, 1).alias("usual_minutes"),
            F.round(F.percentile_approx("seconds", 0.9) / 60, 1).alias("slow_minutes"),
        )
    )


def main():
    run_date = get_run_date()
    source = f"s3a://{BUCKET}/arrivals/"
    target = f"s3a://{BUCKET}/summaries/ride_times/"

    spark = (
        SparkSession.builder
        .appName("mta-ride-times")
        .config("spark.sql.session.timeZone", "UTC")
        # Rerunning a day replaces only that day's folder
        .config("spark.sql.sources.partitionOverwriteMode", "dynamic")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")

    print(f"Reading {source}dt={run_date}/", flush=True)

    arrivals = (
        spark.read
        .option("basePath", source)
        .parquet(f"{source}dt={run_date}/")
    )

    rides = build_ride_times(arrivals).cache()

    (
        rides
        .coalesce(1)
        .write
        .mode("overwrite")
        .partitionBy("dt")
        .parquet(target)
    )

    # Trains leaving Times Sq on the 1, 2 and 3, as a quick check against real life
    summarize(rides).where("from_station = '127'").orderBy("route_id").show(truncate=False)
    print(f"Wrote {rides.count()} rides for {run_date} to {target}", flush=True)

    spark.stop()


if __name__ == "__main__":
    main()
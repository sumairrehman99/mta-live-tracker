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


def seconds_between(start, end):
    return F.expr(f"(unix_millis({end}) - unix_millis({start})) div 1000")


def build_trains(arrivals):
    predictions = (
        arrivals
        # Trip IDs repeat every day, so keep each service day separate
        .withColumn("service_day", F.expr("to_date(arrival_time - INTERVAL 8 HOURS)"))
        .withColumn("seconds_away", seconds_between("received_at", "arrival_time"))
    )

    trains = (
        predictions
        .groupBy("dt", "route_id", "trip_id", "stop_id", "service_day")
        .agg(
            F.expr("""
                min_by(arrival_time, received_at)
                FILTER (WHERE seconds_away BETWEEN 570 AND 630)
            """).alias("shown_at_10"),
            F.expr("""
                min_by(arrival_time, received_at)
                FILTER (WHERE seconds_away <= 60)
            """).alias("shown_at_1"),
            F.max_by("arrival_time", "received_at").alias("last_shown"),
            F.max("received_at").alias("last_seen"),
        )
    )

    return (
        trains
        .where("shown_at_10 IS NOT NULL AND shown_at_1 IS NOT NULL")
        # Skip trains we lost track of before they arrived
        .where(F.abs(seconds_between("last_seen", "last_shown")) <= 120)
        .withColumn("seconds_late", seconds_between("shown_at_10", "shown_at_1"))
    )


def build_daily_accuracy(arrivals):
    over_2_min = F.when(F.col("seconds_late") > 120, 1).otherwise(0)
    over_5_min = F.when(F.col("seconds_late") > 300, 1).otherwise(0)

    return (
        build_trains(arrivals)
        .groupBy("dt", "route_id")
        .agg(
            F.count("*").alias("arrivals"),
            F.round(100 * F.avg(over_2_min), 1).alias("pct_over_2_min_late"),
            F.round(100 * F.avg(over_5_min), 1).alias("pct_over_5_min_late"),
        )
    )


def count_hours(arrivals):
    hours = arrivals.select(F.date_trunc("hour", "received_at")).distinct()
    return hours.count()


def main():
    run_date = get_run_date()
    source = f"s3a://{BUCKET}/arrivals/"
    target = f"s3a://{BUCKET}/summaries/daily_accuracy/"

    spark = (
        SparkSession.builder
        .appName("mta-daily-accuracy")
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

    # Shows whether the archiver ran all day
    hours_covered = count_hours(arrivals)

    accuracy = (
        build_daily_accuracy(arrivals)
        .withColumn("hours_covered", F.lit(hours_covered))
        .cache()
    )

    (
        accuracy
        .coalesce(1)
        .write
        .mode("overwrite")
        .partitionBy("dt")
        .parquet(target)
    )

    accuracy.orderBy(F.desc("pct_over_2_min_late")).show(50, truncate=False)
    print(f"Wrote {accuracy.count()} routes for {run_date} to {target}", flush=True)

    spark.stop()


if __name__ == "__main__":
    main()
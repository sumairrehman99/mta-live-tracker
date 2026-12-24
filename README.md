# MTA Live Tracker

![CI](https://github.com/sumairrehman99/mta-live-tracker/actions/workflows/ci.yml/badge.svg)

When the subway clock says a train is 10 minutes away, can it be trusted?

This project streams live NYC subway data through Kafka, shows upcoming trains in a small web app, and saves every arrival prediction to S3 so the accuracy of those predictions can be measured.

---

## How it works

```text
           MTA GTFS-Realtime feeds (7)
                      |
                      v
                  Producer
                      |
                      v
                    Kafka
                      |
          +-----------+-----------+
          |                       |
          v                       v
      Consumer                Archiver
          |                       |
     +----+----+                  v
     |         |          S3 (every prediction)
     v         v                  |
   Redis   PostgreSQL             v
     |     (1 in 100)           Spark
     v         |                  |
  FastAPI      v                  v
     |        dbt          S3 (daily summaries)
     v     (Airflow)              |
 Streamlit                        v
                               Athena
```

The data takes three separate paths, each with a different job:

- **Redis** keeps only the latest arrivals, so the app is fast
- **PostgreSQL and dbt** hold a small sample used to monitor the pipeline
- **S3, Spark and Athena** keep everything, so full days can be analyzed later

---

## Measuring countdown accuracy

For every train at every stop, the arrival time shown at "10 minutes away" is compared with the one shown at "1 minute away". If the second is more than 2 minutes later, the train counts as late. A Spark job calculates this per route, per day.

The first version of this measurement was wrong. It used the last prediction before a train left the feed as the real arrival time, which made the lettered lines look about 2 minutes late. The error was the same at 1 minute as at 15, even though predicting further ahead should be harder.

Tracing a single E train showed the cause. Once a train is about a minute away, the feed keeps pushing its arrival time back. This happens on most lettered lines, and it was being counted as lateness. Stopping the measurement at "1 minute" fixed the problem, and a unit test now makes sure it doesn't come back.

The Spark results were checked against a separate SQL query in Athena, and all 28 routes matched.

**Limits:** trains that disappear from the feed before they get close are left out, and the data updates about every 35 seconds, so very small differences don't mean much. Results will be added once a few weeks of normal service have been collected.

---

## Running it

```bash
git clone https://github.com/sumairrehman99/mta-live-tracker.git
cd mta-live-tracker
docker compose up -d --build
```

The first build takes a few minutes.

| Service | URL |
|---|---|
| App (Streamlit) | http://localhost:8501 |
| API docs (FastAPI) | http://localhost:8000/docs |
| Airflow (admin / admin) | http://localhost:8080 |

The live app works without an AWS account. The archiver and Spark jobs need one. Without it, the archiver logs upload errors, which can be ignored or stopped with `docker compose stop archiver`.

### Setting up AWS (optional)

1. Choose bucket names in `infra/terraform.tfvars`
2. Run `terraform init` and `terraform apply` in `infra/`
3. Copy the outputs into a `.env` file in the project root:

```text
ARCHIVE_BUCKET=
ARCHIVER_AWS_ACCESS_KEY_ID=
ARCHIVER_AWS_SECRET_ACCESS_KEY=
SPARK_AWS_ACCESS_KEY_ID=
SPARK_AWS_SECRET_ACCESS_KEY=
```

4. Put the bucket name in `athena/create_table.sql` and run it in the Athena console

---

## The pipeline

### Producer and consumer

The producer checks 7 MTA feeds about every 30 seconds, decodes them, and sends each arrival to Kafka. If one feed is down, it is skipped and the rest carry on.

The consumer:

- Keeps the next 5 arrivals for each route and stop in Redis
- Saves every 100th message to PostgreSQL
- Records how many messages it handles
- Reconnects if PostgreSQL restarts

### Archiver

The archiver has its own Kafka consumer group, so it gets every message without affecting the main consumer. Every 5 minutes it writes a Parquet file to S3, in folders by date and hour (UTC).

Messages are only marked as done after the upload succeeds. A crash may save a few messages twice, but won't lose any that Kafka still has.

### Spark jobs

| Job | Output |
|---|---|
| `daily_route_summary` | Updates, trips and stops per route |
| `daily_accuracy` | Share of arrivals that slipped by more than 2 and 5 minutes, per route |

Each job reads one day from S3 and writes a small table back. Running a day twice replaces it instead of adding duplicates.

```bash
# Yesterday (UTC)
docker compose run --rm spark-job

# A chosen job and day
SPARK_JOB=daily_accuracy RUN_DATE=2026-12-23 docker compose run --rm spark-job
```

Athena could handle this much data on its own. Spark keeps the logic in Python, where it can be unit tested, and leaves room for heavier jobs later.

### dbt and Airflow

Airflow runs dbt every 15 minutes. It builds 2 staging views and 4 tables:

| Table | What's in it |
|---|---|
| `route_metrics` | Updates, trips and stops per route |
| `stop_metrics` | Updates and routes per stop |
| `hourly_ingestion_metrics` | Messages, routes and stops per hour |
| `pipeline_health` | Consumer throughput over time |

11 dbt tests check for duplicates, missing values, unknown routes and negative numbers. One of them fails if no new data has arrived in 30 minutes.

### API

| Endpoint | What it returns |
|---|---|
| `GET /arrivals?route=A&stop_id=A27N` | Next trains for a route at a stop |
| `GET /nearby_arrivals?lat=40.75&lon=-73.99&radius=1500` | Next trains at stations within a radius, in meters |

---

## Testing

Every pull request runs three checks in GitHub Actions:

- **Lint and unit tests:** ruff, plus pytest for the feed parser, API and archiver. The archiver tests use a fake S3, so they don't need AWS.
- **dbt:** builds and tests every model against a temporary PostgreSQL database
- **Spark:** runs both jobs' logic on made-up trains with known answers

To run the Python tests locally:

```bash
pip install -r requirements-dev.txt
python -m pytest
```

The Spark tests are skipped if Spark isn't installed.

---

## Numbers

- 25,000-30,000 messages a minute through Kafka
- 50 million+ predictions archived so far
- 0.47 ms average response time for `/arrivals`, measured inside the API over 50 requests

---

## Tools

| Area | Tools |
|---|---|
| Streaming | Kafka, Python |
| Storage | S3 (Parquet), PostgreSQL, Redis |
| Processing | Spark, dbt, Athena |
| Scheduling | Airflow |
| App | FastAPI, Streamlit |
| Infrastructure | Docker Compose, Terraform |
| Testing | pytest, ruff, GitHub Actions |

---

## What's next

- Publish the accuracy results with a dashboard
- Run the Spark jobs on a schedule (they are started by hand for now)
- Send an alert when the archiver stops

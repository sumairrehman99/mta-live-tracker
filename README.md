# MTA Live Tracker

A real-time NYC subway tracking and analytics platform built on live MTA GTFS-Realtime data. Train updates stream through Kafka, live arrivals are served from Redis through a FastAPI backend and Streamlit dashboard, and a sample of the stream lands in PostgreSQL where dbt models it into tested analytics marts on an Airflow schedule.

I built this project to get hands-on with real-time data engineering: event streaming, analytics engineering, data quality testing, and workflow orchestration.

---

## Quickstart

```bash
git clone https://github.com/sumairrehman99/mta-live-tracker.git
cd mta-live-tracker
docker compose up -d --build
```

The first build takes a few minutes. After that, everything starts with `docker compose up -d` and stops with `docker compose down`.

| Service | URL |
|---|---|
| Frontend (Streamlit) | http://localhost:8501 |
| API docs (FastAPI) | http://localhost:8000/docs |
| Airflow (admin / admin) | http://localhost:8080 |

---

## Architecture

```text
              MTA GTFS-Realtime feeds (7 feed groups)
                              |
                              v
                       Kafka Producer
                              |
                              v
                        Apache Kafka
                              |
                              v
                       Kafka Consumer
                              |
              +---------------+---------------+
              |                               |
              v                               v
         Redis                       PostgreSQL
  (latest arrivals per          (1-in-100 sample of updates
   route and stop)               + pipeline metrics)
              |                               |
              v                               v
         FastAPI  <---  Streamlit    dbt staging -> marts -> tests
                                              ^
                                              |
                                  Airflow DAG (every 15 min)
```

---

## Data Pipeline

### Ingestion

A Python producer polls the 7 MTA subway feed groups (1234567, ACE, BDFM, G, JZ, L, NQRW) every 30 seconds, decodes the GTFS-Realtime protobuf messages, and publishes each arrival to the `train-updates` Kafka topic. A failing or slow feed is skipped for that cycle instead of stopping the producer.

### Processing

The Kafka consumer reads each event and:

- Keeps the next 5 upcoming arrivals for every route and stop, and writes them to Redis with a 2-minute expiry
- Writes every 100th message to PostgreSQL (`train_updates`) for analytics
- Records throughput every 60 seconds to PostgreSQL (`pipeline_metrics`)
- Reconnects to PostgreSQL automatically if the connection drops

---

## Backend API

The API is built with FastAPI and reads live data from Redis.

| Endpoint | Description |
|---|---|
| `GET /arrivals?route=A&stop_id=A27N` | Upcoming arrivals for a route at a stop, with minutes away |
| `GET /nearby_arrivals?lat=40.75&lon=-73.99&radius=1500` | Arrivals at all stations within a radius (meters), sorted by distance |

Each `/arrivals` response includes `latency_ms` (total handler time) and `redis_latency_ms` (Redis read time).

---

## Analytics Engineering

### dbt Models

```text
train_updates, pipeline_metrics   (raw, written by the consumer)
              |
              v
staging (views)
  stg_train_updates
  stg_pipeline_metrics
              |
              v
marts (tables)
  route_metrics              updates, trips, and stops per route
  stop_metrics               updates and routes per stop
  hourly_ingestion_metrics   messages, active routes, and active stops per hour
  pipeline_health            consumer throughput over time
```

### Data Quality Tests

11 dbt tests run after every model build:

| Model | Test |
|---|---|
| `stg_train_updates` | `id` is unique and not null |
| `stg_train_updates` | `route_id` and `trip_id` are not null |
| `stg_train_updates` | `route_id` is a known subway route (accepted values, warns on new routes) |
| `stg_train_updates` | Freshness: new data has arrived in the last 30 minutes (custom test) |
| `stg_pipeline_metrics` | `id` is unique and not null |
| `stg_pipeline_metrics` | `messages_processed` and `messages_per_second` are not null |
| `stg_pipeline_metrics` | `messages_per_second` is never negative (`dbt_utils.expression_is_true`) |

The custom freshness test fails if the pipeline stops receiving data:

```sql
select
    max(received_at) as latest_update
from {{ ref('stg_train_updates') }}
having max(received_at) < now() - interval '30 minutes'
```

To run the models and tests by hand:

```bash
docker compose exec airflow-scheduler bash -c "cd /opt/airflow/mta_dbt && dbt build"
```

---

## Airflow Orchestration

The `mta_dbt_pipeline` DAG runs every 15 minutes:

```text
dbt_deps  ->  dbt_run  ->  dbt_test
```

1. `dbt_deps` installs dbt packages (dbt_utils)
2. `dbt_run` builds the staging views and mart tables
3. `dbt_test` runs all data quality tests

Failed tasks retry once after 5 minutes.

---
## Data Lake Archive (S3 + Athena)

PostgreSQL keeps a 1-in-100 sample for dbt, so a separate archiver keeps every message:

```text
Kafka ──► archiver ──► S3: arrivals/dt=YYYY-MM-DD/hour=HH/*.parquet ──► Athena
```

- The archiver is its own Kafka consumer group, so it receives the full stream without affecting the main consumer
- Every 5 minutes it writes a batch to S3 as Parquet, partitioned by date and hour (UTC)
- Kafka offsets are committed only after a successful upload (at-least-once delivery)
- Athena queries the files with partition projection, so new days are queryable automatically
- AWS resources (buckets, a write-only IAM user, an Athena workgroup with a 1 GB per-query scan limit, and a 30-day lifecycle rule) are defined in Terraform in `infra/`

Example queries are in `athena/queries.sql`.

## Batch Processing (Spark)

A PySpark job turns each day of raw arrivals into a small summary per route:

```text
S3 arrivals/dt=.../hour=.../  ->  Spark  ->  S3 summaries/daily_route_summary/dt=.../  ->  Athena
```

- Reads only the requested day and calculates updates, distinct trips, distinct stops, and first/last seen per route
- Writes one Parquet file per day, and rerunning a day replaces only that day
- Runs in the official Apache Spark Docker image with its own AWS user, which can read the archive but only write to `summaries/`
- Results were checked against the raw data in Athena

Athena could handle this at the current size. I used Spark to keep the logic in tested Python, and to extend it to heavier jobs later.

Run it for yesterday (UTC), or for a chosen day:

```bash
docker compose run --rm spark-job
RUN_DATE=2026-12-22 docker compose run --rm spark-job
```


## Performance

- Streaming throughput: approximately 25,000–30,000 messages/minute through Kafka
- `/arrivals` handler latency: 0.47 ms average over 50 requests

---

## Technology Stack

| Area | Tools |
|---|---|
| Streaming | Apache Kafka, Python |
| Storage | PostgreSQL, Redis |
| Analytics engineering | dbt, dbt_utils, SQL |
| Orchestration | Apache Airflow |
| Backend | FastAPI |
| Frontend | Streamlit |
| Infrastructure | Docker, Docker Compose |
| Cloud and data lake | AWS S3, Parquet, Athena, Terraform |
| Batch processing | Apache Spark (PySpark) |

---

## Future Improvements

- Add CI with GitHub Actions (linting, unit tests, dbt build)
- Archive the stream to S3 as Parquet and query it with Athena
- Add incremental dbt models
- Add monitoring and alerting on pipeline failures
- Deploy to the cloud

---

## What I Learned

- Designing a streaming pipeline with Kafka producers and consumers
- Separating a low-latency serving layer (Redis) from an analytics layer (PostgreSQL + dbt)
- Building layered dbt models with automated data quality tests
- Orchestrating dbt with Airflow and debugging containerized services
- Making a multi-service Docker Compose stack start cleanly from a fresh clone

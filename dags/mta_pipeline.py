from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator

DBT_DIR = "/opt/airflow/mta_dbt"

default_args = {
    "owner": "mta",
    "retries": 1,
    "retry_delay": timedelta(minutes=5),
}

with DAG(
    dag_id="mta_dbt_pipeline",
    default_args=default_args,
    description="Run dbt transformations and tests for MTA analytics",
    schedule="*/15 * * * *",  # every 15 minutes
    start_date=datetime(2026, 7, 1),
    catchup=False,
) as dag:

    # Installs packages from packages.yml (dbt_utils). Needed in a fresh container.
    dbt_deps = BashOperator(
        task_id="dbt_deps",
        bash_command=f"cd {DBT_DIR} && dbt deps",
    )

    dbt_run = BashOperator(
        task_id="dbt_run",
        bash_command=f"cd {DBT_DIR} && dbt run",
    )

    dbt_test = BashOperator(
        task_id="dbt_test",
        bash_command=f"cd {DBT_DIR} && dbt test",
    )

    dbt_deps >> dbt_run >> dbt_test
"""
Smoke test cho môi trường local: kiểm tra Postgres warehouse, DuckDB và dbt.
Trigger tay trên UI sau khi `docker compose up`.
"""

import os
from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.operators.python import PythonOperator
from airflow.providers.postgres.hooks.postgres import PostgresHook


def check_postgres_warehouse():
    hook = PostgresHook(postgres_conn_id="postgres_warehouse")
    version = hook.get_first("select version()")[0]
    print(f"Postgres warehouse OK: {version}")


def check_duckdb():
    import duckdb

    path = os.environ["DUCKDB_PATH"]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with duckdb.connect(path) as con:
        version = con.execute("select version()").fetchone()[0]
    print(f"DuckDB OK ({version}): {path}")


def show_duckdb_healthcheck():
    """Đọc lại dữ liệu dbt vừa ghi vào DuckDB để xác nhận end-to-end."""
    import duckdb

    path = os.environ["DUCKDB_PATH"]
    with duckdb.connect(path, read_only=True) as con:
        tables = con.execute(
            "select table_schema, table_name, table_type from information_schema.tables "
            "where table_schema not in ('information_schema', 'pg_catalog') order by 1, 2"
        ).fetchall()
        print("Objects trong DuckDB:")
        for schema, name, kind in tables:
            print(f"  {schema}.{name} ({kind})")

        rows = con.execute("select * from staging.stg_healthcheck").fetchall()
    if not rows:
        raise ValueError("staging.stg_healthcheck không có dữ liệu")
    print(f"staging.stg_healthcheck ({len(rows)} rows): {rows}")


with DAG(
    dag_id="smoke_test_local_env",
    start_date=datetime(2026, 1, 1),
    schedule=None,
    catchup=False,
    # DuckDB chỉ cho 1 process ghi file -> không cho 2 run chạy chồng nhau
    max_active_runs=1,
    tags=["infra", "smoke-test"],
) as dag:
    postgres_ok = PythonOperator(
        task_id="check_postgres_warehouse",
        python_callable=check_postgres_warehouse,
    )

    duckdb_ok = PythonOperator(
        task_id="check_duckdb",
        python_callable=check_duckdb,
    )

    dbt_debug = BashOperator(
        task_id="dbt_debug",
        bash_command="cd $DBT_PROJECT_DIR && dbt debug",
    )

    # packages-install-path=/tmp/dbt_packages mất khi container bị tạo lại -> luôn deps trước
    dbt_deps = BashOperator(
        task_id="dbt_deps",
        bash_command="cd $DBT_PROJECT_DIR && dbt deps",
    )

    dbt_run = BashOperator(
        task_id="dbt_run_healthcheck",
        bash_command="cd $DBT_PROJECT_DIR && dbt run --select stg_healthcheck",
    )

    dbt_run_duckdb = BashOperator(
        task_id="dbt_run_healthcheck_duckdb",
        bash_command="cd $DBT_PROJECT_DIR && dbt run --select stg_healthcheck --target duckdb",
    )

    duckdb_data = PythonOperator(
        task_id="show_duckdb_healthcheck",
        python_callable=show_duckdb_healthcheck,
        # Retry nếu file .duckdb đang bị process khác giữ lock
        retries=3,
        retry_delay=timedelta(seconds=20),
    )

    [postgres_ok, duckdb_ok] >> dbt_debug >> dbt_deps >> [dbt_run, dbt_run_duckdb]
    dbt_run_duckdb >> duckdb_data

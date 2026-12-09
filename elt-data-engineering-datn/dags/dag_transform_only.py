"""
Chỉ chạy bước Transform (dbt) + nạp DuckDB – KHÔNG cào website.

Dùng khi: sửa model dbt / seed / test, hoặc muốn dựng lại tầng marts và dashboard từ dữ liệu raw đã có.
    dbt_seed -> dbt_run -> dbt_test -> dbt_docs_generate (file tĩnh, có sơ đồ lineage)
                                    └-> load_duckdb (marts -> fnb_marts.duckdb)
Trigger tay trên giao diện Airflow (không có lịch). Tham số:
    full_refresh = true  -> dựng lại toàn bộ model nạp tăng dần (vd. sau khi sửa quy tắc tách quy cách)
    select               -> chỉ chạy một phần (cú pháp dbt), vd. "marts" hoặc "int_product_pack_parsed+"
"""

import os
from datetime import timedelta

import pendulum
from airflow.decorators import dag, task
from airflow.models.param import Param
from airflow.operators.bash import BashOperator
from fnb.alerts import task_failure_alert, task_success_resolve

VN_TZ = "Asia/Ho_Chi_Minh"
WAREHOUSE_CONN = "postgres_warehouse"
DBT = "cd $DBT_PROJECT_DIR && ([ -d /tmp/dbt_packages/dbt_utils ] || dbt deps) && dbt"
DUCKDB_MARTS_PATH = os.path.join(os.path.dirname(os.environ.get("DUCKDB_PATH", "/opt/airflow/datawarehouse/duckdb/x")),
                                 "fnb_marts.duckdb")
# tham số -> cờ dòng lệnh dbt (Jinja của Airflow)
SELECT = "{{ ('-s ' ~ params.select) if params.select else '' }}"
FULL_REFRESH = "{{ '--full-refresh' if params.full_refresh else '' }}"


@dag(
    dag_id="transform_only",
    start_date=pendulum.datetime(2026, 12, 1, tz=VN_TZ),
    schedule=None,
    catchup=False,
    max_active_runs=1,
    default_args={"on_failure_callback": task_failure_alert,     # tác vụ lỗi -> Telegram
                  "on_success_callback": task_success_resolve},  # chạy lại thành công -> sửa tin thành "đã khắc phục"
    params={
        "full_refresh": Param(False, type="boolean",
                              description="True = dựng lại toàn bộ model nạp tăng dần (int_product_pack_parsed)"),
        "select": Param("", type="string",
                        description="Để trống = toàn bộ. Cú pháp dbt, vd. marts hoặc int_product_pack_parsed+"),
    },
    tags=["transform", "dbt", "duckdb"],
)
def transform_only():
    dbt_seed = BashOperator(task_id="dbt_seed", bash_command=f"{DBT} seed")
    dbt_run = BashOperator(task_id="dbt_run", bash_command=f"{DBT} run {SELECT} {FULL_REFRESH}",
                           execution_timeout=timedelta(minutes=30))
    dbt_test = BashOperator(task_id="dbt_test", bash_command=f"{DBT} test {SELECT}",
                            execution_timeout=timedelta(minutes=30))
    dbt_docs = BashOperator(task_id="dbt_docs_generate", bash_command=f"{DBT} docs generate --static")

    @task(retries=3, retry_delay=timedelta(seconds=30))
    def load_duckdb():
        """Chép tầng marts (đã qua dbt_test) sang file DuckDB cho dashboard (dùng chung với DAG crawl_fnb)."""
        from airflow.providers.postgres.hooks.postgres import PostgresHook
        from fnb.replica import export_schema

        c = PostgresHook.get_connection(WAREHOUSE_CONN)
        counts = export_schema(
            dict(host=c.host, port=c.port or 5432, dbname=c.schema, user=c.login, password=c.password),
            DUCKDB_MARTS_PATH,
        )
        for t, n in counts.items():
            print(f"marts.{t:24} {n:>8} dòng")

    dbt_seed >> dbt_run >> dbt_test >> [dbt_docs, load_duckdb()]


transform_only()

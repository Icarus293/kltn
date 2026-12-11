"""
Bảo trì hằng ngày: dọn các lượt chạy "rỗng" của crawl_fnb cho lưới Airflow gọn (fnb/maintenance.py).

crawl_fnb kiểm tra mỗi giờ 05:05 -> 23:05 để thu thập bù; phần lớn lượt không có gì mới (tác vụ bị bỏ qua, ô hồng).
DAG này chạy 23:50 mỗi ngày, xóa bản ghi các lượt đó:
  - lượt rỗng thành công: xóa ngay; lượt rỗng bị lỗi, cũ hơn 7 ngày (giữ để xem nguyên nhân)
  - (crawl_fnb cũng tự dọn như vậy ở task check_anomalies mỗi giờ; DAG này là lớp dự phòng)
  - lượt có nạp dữ liệu: giữ mãi; dữ liệu kho và tệp log không bị ảnh hưởng
Cũng dọn lịch sử của chính DAG này sau 7 ngày, rồi xóa tin Telegram của các lượt đã dọn (fnb/alerts.py).
"""

import pendulum
from airflow.decorators import dag, task

from fnb.alerts import task_failure_alert, task_success_resolve

VN_TZ = "Asia/Ho_Chi_Minh"


@dag(
    dag_id="maintenance_cleanup",
    start_date=pendulum.datetime(2026, 12, 9, tz=VN_TZ),
    schedule="50 23 * * *",
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 1, "on_failure_callback": task_failure_alert,
                  "on_success_callback": task_success_resolve},
    tags=["maintenance"],
)
def maintenance_cleanup():
    @task
    def cleanup_crawl_runs():
        from fnb.maintenance import cleanup_runs

        # crawl_fnb đã tự dọn lượt rỗng mỗi giờ (check_anomalies); đây là lớp dự phòng
        return cleanup_runs("crawl_fnb", loaded_task="dbt_seed", empty_days=0, failed_days=7)

    @task
    def cleanup_own_runs():
        from fnb.maintenance import cleanup_runs

        # DAG này không nạp dữ liệu -> mọi lượt cũ hơn 7 ngày đều xóa
        return cleanup_runs("maintenance_cleanup", loaded_task=None, empty_days=7, failed_days=7)

    @task
    def clean_telegram_messages():
        """Xóa tin Telegram của các lượt vừa dọn (quá 48 giờ thì sửa thành "🗑 Lượt chạy đã được dọn")."""
        from airflow.providers.postgres.hooks.postgres import PostgresHook
        from fnb.alerts import sync_run_messages

        with PostgresHook(postgres_conn_id="postgres_warehouse").get_conn() as conn:
            return sync_run_messages(conn)

    cleanup_crawl_runs() >> cleanup_own_runs() >> clean_telegram_messages()


maintenance_cleanup()

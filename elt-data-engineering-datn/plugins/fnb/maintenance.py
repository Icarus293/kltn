"""Dọn lịch sử lượt chạy DAG cho gọn giao diện Airflow (chỉ xóa bản ghi lượt chạy trong DB metadata của Airflow;
dữ liệu kho, nhật ký thu thập raw._ingestion_log và tệp log trên đĩa giữ nguyên).

DAG crawl_fnb chạy mỗi giờ để thu thập bù danh mục còn thiếu -> phần lớn lượt chỉ kiểm tra rồi bỏ qua (ô hồng trên
lưới). Quy tắc:
  - lượt "rỗng" (không nạp được gì: dbt_seed không chạy thành công) và đã THÀNH CÔNG, cũ hơn `empty_days` ngày -> xóa
  - lượt rỗng bị LỖI: giữ `failed_days` ngày để còn xem nguyên nhân, sau đó xóa
  - lượt có nạp dữ liệu: không bao giờ xóa; lượt đang chạy / đang chờ: không đụng tới
  - lượt THEO LỊCH mới nhất: luôn giữ. Scheduler tính lượt kế tiếp từ lượt theo lịch cuối cùng; xóa nó thì
    (catchup=False) scheduler tạo lại và chạy ngay khung giờ đó.
Chạy tay (xem trước, không xóa):  cd /opt/airflow/plugins && python -m fnb.maintenance
"""

from __future__ import annotations

import sys
from datetime import timedelta


def cleanup_runs(dag_id: str = "crawl_fnb", loaded_task: str = "dbt_seed", empty_days: int = 1,
                 failed_days: int = 7, dry_run: bool = False) -> dict:
    # nạp bảng ab_user: khóa ngoại dag_run_note.user_id cần khi ORM xóa DagRun
    from airflow.providers.fab.auth_manager.models import User  # noqa: F401
    from airflow.models import DagRun, TaskInstance
    from airflow.utils import timezone
    from airflow.utils.session import create_session
    from airflow.utils.state import DagRunState
    from airflow.utils.types import DagRunType

    now = timezone.utcnow()
    result = {"kept_loaded": 0, "deleted_empty": 0, "deleted_failed": 0, "kept_recent": 0}
    with create_session() as s:
        runs = s.query(DagRun).filter(DagRun.dag_id == dag_id,
                                      DagRun.state.in_([DagRunState.SUCCESS, DagRunState.FAILED])).all()
        latest_scheduled = (s.query(DagRun.run_id).filter(DagRun.dag_id == dag_id,
                                                          DagRun.run_type == DagRunType.SCHEDULED)
                            .order_by(DagRun.execution_date.desc()).limit(1).scalar())
        for r in runs:
            if r.run_id == latest_scheduled:
                result["kept_recent"] += 1
                continue
            loaded = s.query(TaskInstance).filter(TaskInstance.dag_id == dag_id, TaskInstance.run_id == r.run_id,
                                                  TaskInstance.task_id == loaded_task,
                                                  TaskInstance.state == "success").count() if loaded_task else 0
            if loaded:
                result["kept_loaded"] += 1
                continue
            age = now - (r.end_date or r.start_date or now)
            limit = timedelta(days=empty_days if r.state == DagRunState.SUCCESS else failed_days)
            if age < limit:
                result["kept_recent"] += 1
                continue
            result["deleted_failed" if r.state == DagRunState.FAILED else "deleted_empty"] += 1
            if not dry_run:
                s.delete(r)
        if dry_run:
            s.rollback()
    print(f"{dag_id}: {result}" + (" (xem trước, chưa xóa)" if dry_run else ""))
    return result


if __name__ == "__main__":
    cleanup_runs(dry_run="--delete" not in sys.argv)

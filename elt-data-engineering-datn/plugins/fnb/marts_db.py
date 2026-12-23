"""Đọc tầng marts ĐÃ CÔNG BỐ (tệp DuckDB) cho bot Telegram và bản tin giá.

Vì sao không đọc marts trên PostgreSQL: `dbt run` ghi đè marts trên PostgreSQL TRƯỚC khi `dbt test` chạy. Nếu kiểm
thử lỗi, PostgreSQL vẫn giữ dữ liệu chưa đạt; còn tệp DuckDB chỉ được thay (task `load_duckdb`, ghi tệp tạm rồi
os.replace) khi `dbt_test` đạt. DuckDB vì vậy là bước "công bố" (write -> audit -> publish): dashboard, bot và bản
tin cùng đọc một bản dữ liệu đã qua kiểm thử.

Dữ liệu vận hành (raw._ingestion_log, raw._alert_log...) không qua dbt nên vẫn đọc trực tiếp từ PostgreSQL.

Câu SQL viết theo kiểu tham số của psycopg2 (`%(ten)s`) để dùng chung; hàm `rows` tự đổi sang `$ten` của DuckDB.
"""

from __future__ import annotations

import os
import re

# cùng quy ước với DAG crawl_fnb / transform_only: fnb_marts.duckdb nằm cạnh DUCKDB_PATH
MARTS_PATH = os.environ.get("DUCKDB_MARTS_PATH") or os.path.join(
    os.path.dirname(os.environ.get("DUCKDB_PATH", "/opt/airflow/datawarehouse/duckdb/x")), "fnb_marts.duckdb")

_PARAM = re.compile(r"%\((\w+)\)s")


class MartsUnavailable(RuntimeError):
    """Chưa có tệp DuckDB (chưa từng chạy load_duckdb)."""


def to_duckdb_sql(sql: str) -> str:
    """'... = %(d)s' -> '... = $d'."""
    return _PARAM.sub(r"$\1", sql)


def rows(sql: str, params: dict | None = None) -> list[tuple]:
    """Chạy một truy vấn trên bản marts đã công bố. Mở kết nối chỉ đọc rồi đóng ngay, để không giữ tệp khi
    load_duckdb cần thay tệp mới."""
    import duckdb

    if not os.path.exists(MARTS_PATH):
        raise MartsUnavailable(f"Chưa có tệp {MARTS_PATH} – task load_duckdb chưa chạy lần nào")
    con = duckdb.connect(MARTS_PATH, read_only=True)
    try:
        used = set(_PARAM.findall(sql))   # DuckDB báo lỗi nếu truyền tham số thừa -> chỉ truyền tham số có trong câu
        args = {k: v for k, v in (params or {}).items() if k in used}
        sql = to_duckdb_sql(sql)
        return con.execute(sql, args).fetchall() if args else con.execute(sql).fetchall()
    finally:
        con.close()

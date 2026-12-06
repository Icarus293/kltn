"""Đọc dữ liệu từ file DuckDB (tầng marts) – chỉ đọc, mở rồi đóng ngay.

- Mỗi truy vấn mở file ở chế độ read_only rồi đóng ngay: không giữ khóa file, để task load_duckdb
  của Airflow luôn thay được file mới.
- Kết quả được cache theo THỜI ĐIỂM SỬA FILE: khi DAG ghi file mới, khóa cache đổi -> dashboard tự
  đọc dữ liệu mới ở lần tải trang kế tiếp, không cần khởi động lại.
"""

import os

import duckdb
import pandas as pd
import streamlit as st

DB_PATH = os.environ.get("DUCKDB_MARTS_PATH", "/datawarehouse/duckdb/fnb_marts.duckdb")


def file_version() -> float | None:
    """Thời điểm sửa file (None nếu chưa có file – DAG chưa chạy load_duckdb lần nào)."""
    try:
        return os.path.getmtime(DB_PATH)
    except FileNotFoundError:
        return None


@st.cache_data(show_spinner=False, max_entries=64)
def _query(sql: str, params: tuple, version: float) -> pd.DataFrame:
    with duckdb.connect(DB_PATH, read_only=True) as con:
        return con.execute(sql, list(params)).df()


def q(sql: str, *params) -> pd.DataFrame:
    return _query(sql, params, file_version())


def require_data() -> None:
    if file_version() is None:
        st.warning(f"Chưa có file dữ liệu `{DB_PATH}`. Hãy chạy DAG `crawl_fnb` (task `load_duckdb`) trên Airflow.")
        st.stop()


def exported_at() -> pd.Timestamp:
    return q("select max(exported_at) as t from _meta")["t"].iloc[0]


LATEST = "Mới nhất của mỗi siêu thị"


def pick_snapshot(key: str, label: str = "Dữ liệu"):
    """Ô chọn ngày: mặc định LATEST = mỗi website lấy lần thu thập mới nhất của chính nó, để so sánh luôn đủ
    các website kể cả khi hôm nay có web chưa tới lượt cào; hoặc chọn một ngày cụ thể."""
    options = [LATEST] + snapshot_dates()
    return st.selectbox(label, options, key=key, width=230,
                        format_func=lambda x: x if x == LATEST else x.strftime("%d/%m/%Y"))


def snapshot_filter(choice, table: str = "t") -> tuple[str, tuple]:
    """Điều kiện SQL cho lựa chọn ở pick_snapshot (bảng có cột site, snapshot_date)."""
    if choice == LATEST:
        return (f"{table}.snapshot_date = (select max(x.d) from ("
                f"select site, snapshot_date as d from marts.mart_category_compare union all "
                f"select site, snapshot_date from marts.mart_fnb_menu) x where x.site = {table}.site)", ())
    return f"{table}.snapshot_date = ?", (choice,)


def site_dates() -> pd.DataFrame:
    """Ngày thu thập mới nhất của từng website (hiện kèm khi xem chế độ LATEST)."""
    return q("""select s.site_name, max(f.snapshot_date) as d from marts.fct_price_daily f
                join marts.dim_site s using (site) group by 1 order by 1""")


def snapshot_dates() -> list:
    """Các ngày có dữ liệu giá siêu thị, mới nhất trước."""
    df = q("select distinct snapshot_date from marts.fct_price_daily order by 1 desc")
    return [d.date() if hasattr(d, "date") else d for d in df["snapshot_date"]]

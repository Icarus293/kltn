"""Lưu / đọc HTML gốc (tầng raw trên đĩa).

Đường dẫn: <RAW_DIR>/fnb/snapshot_date=YYYY-MM-DD/<site>/<category>.html.gz (+ .json thống kê lần cào).
Cào lại trong cùng ngày ghi đè file của ngày đó (giống snapshot trong database).
"""

import gzip
import json
import os
from datetime import date
from pathlib import Path

RAW_DIR = Path(os.getenv("RAW_DIR", "/opt/airflow/data/raw")) / "fnb"


def save_page(site: str, category: str, snapshot_date: date, html: str, meta: dict) -> str:
    folder = RAW_DIR / f"snapshot_date={snapshot_date.isoformat()}" / site
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{category}.html.gz"
    tmp = path.with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        f.write(html)
    tmp.replace(path)  # ghi file tạm rồi đổi tên: không để lại file hỏng nếu bị ngắt giữa chừng
    path.with_suffix("").with_suffix(".json").write_text(
        json.dumps(meta, ensure_ascii=False, default=str), encoding="utf-8"
    )
    return str(path)


def load_page(path: str) -> str:
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return f.read()

"""Nạp kết quả parse vào lớp raw của PostgreSQL warehouse + nhật ký thu thập."""

import json
from dataclasses import asdict
from datetime import date, datetime

from psycopg2.extras import Json, execute_values

from fnb.base import ParseResult

DDL = """
CREATE TABLE IF NOT EXISTS raw.fnb_product_snapshot (
    site            text        NOT NULL,
    category        text        NOT NULL,
    product_id      text        NOT NULL,
    snapshot_date   date        NOT NULL,
    product_name    text,
    product_url     text,
    price           bigint,
    list_price      bigint,
    discount_pct    numeric(5,1),
    unit_text       text,
    unit_price_text text,
    promo_text      text,
    rating          numeric(3,1),
    rating_count    integer,
    view_count      integer,
    sold_qty        integer,
    group_name      text,
    store           text,
    payload         jsonb,
    _source_file    text,
    _run_id         text        NOT NULL,
    _loaded_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_fnb_snapshot_site_date
    ON raw.fnb_product_snapshot (site, snapshot_date, category);

CREATE TABLE IF NOT EXISTS raw._ingestion_log (
    run_id          text        NOT NULL,
    site            text        NOT NULL,
    category        text        NOT NULL,
    snapshot_date   date        NOT NULL,
    started_at      timestamptz NOT NULL,
    finished_at     timestamptz NOT NULL DEFAULT now(),
    crawl_seconds   numeric(7,1),
    actions         integer,      -- số lần cuộn / bấm "Xem thêm"
    items_seen      integer,      -- số thẻ trình duyệt đếm được lúc cào
    offer_count     integer,      -- tổng số website công bố (nếu có)
    rows_extracted  integer,
    rows_loaded     integer,
    coverage_pct    numeric(5,1),
    raw_file        text,
    status          text        NOT NULL,   -- success | skipped (bỏ qua danh mục, xem cột error)
    error           text
);

-- nhóm chuẩn dùng chung giữa các website (khai báo `group` trong categories.yaml)
ALTER TABLE raw.fnb_product_snapshot ADD COLUMN IF NOT EXISTS category_group text;
ALTER TABLE raw._ingestion_log ADD COLUMN IF NOT EXISTS category_group text;
-- nạp được nhưng thiếu nhiều so với lịch sử (status vẫn 'success' vì dữ liệu đã nạp) -> lượt sau cào lại
ALTER TABLE raw._ingestion_log ADD COLUMN IF NOT EXISTS partial boolean NOT NULL DEFAULT false;
"""

COLUMNS = [
    "site", "category", "product_id", "snapshot_date", "product_name", "product_url", "price",
    "list_price", "discount_pct", "unit_text", "unit_price_text", "promo_text", "rating",
    "rating_count", "view_count", "sold_qty", "group_name", "store", "payload", "_source_file", "_run_id",
    "category_group",
]


def ensure_tables(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(DDL)
    conn.commit()


SITE_DOWN_MIN = 3   # một lượt: website lỗi >= 3 danh mục và không danh mục nào thành công = cả website hỏng


def categories_done(conn, snapshot_date: date, max_skips: int = 2) -> set[tuple[str, str]]:
    """(website, danh mục) không cần thu thập nữa trong ngày: đã thành công, hoặc đã bị bỏ qua
    `max_skips` lần (vd. trang trống) – để lượt chạy mỗi giờ không mở đi mở lại trang không có dữ liệu.
    KHÔNG tính vào giới hạn (lượt sau tự thử lại):
    - lỗi tạm thời (RobotsUnavailable, NetworkUnavailable – mất mạng, website lỗi tạm thời);
    - lỗi trong lượt mà CẢ WEBSITE hỏng (>= SITE_DOWN_MIN danh mục lỗi, không danh mục nào thành công): dấu hiệu
      website đổi giao diện / sập, không phải danh mục đó trống. 16/12 Lotte Mart đổi giao diện: 2 lượt lỗi cả 17
      danh mục làm hết giới hạn -> sửa code xong vẫn phải cào bù bằng tay; nay sửa xong là lượt mỗi giờ tự cào lại.
    Lần nạp "thiếu" (partial) chưa tính là xong: lượt sau cào lại; thiếu `max_skips` lần thì chấp nhận
    (có thể website thật sự bớt sản phẩm)."""
    with conn.cursor() as cur:
        cur.execute(
            """
            WITH l AS (
                SELECT site, category, status, partial, error,
                       count(*) OVER w AS run_n,
                       count(*) FILTER (WHERE status = 'success') OVER w AS run_ok
                FROM raw._ingestion_log
                WHERE snapshot_date = %(d)s
                WINDOW w AS (PARTITION BY run_id, site)
            )
            SELECT site, category FROM l
            GROUP BY site, category
            HAVING bool_or(status = 'success' AND NOT partial)
                OR count(*) FILTER (WHERE (status = 'success' AND partial)
                                       OR (status = 'skipped'
                                           AND coalesce(error, '') NOT LIKE '%%RobotsUnavailable%%'
                                           AND coalesce(error, '') NOT LIKE '%%NetworkUnavailable%%'
                                           AND NOT (run_ok = 0 AND run_n >= %(down)s))) >= %(max)s
            """,
            {"d": snapshot_date, "max": max_skips, "down": SITE_DOWN_MIN},
        )
        return {(s, c) for s, c in cur.fetchall()}


def category_history(conn, site: str, category: str, snapshot_date: date) -> tuple[float | None, int, int]:
    """(trung vị số sản phẩm 7 ngày trước, số ngày có dữ liệu, số dòng đã nạp hôm nay) của một danh mục."""
    with conn.cursor() as cur:
        cur.execute(
            """
            WITH h AS (SELECT snapshot_date, count(*) AS n FROM raw.fnb_product_snapshot
                       WHERE site = %(s)s AND category = %(c)s
                         AND snapshot_date BETWEEN %(d)s::date - 7 AND %(d)s::date - 1
                       GROUP BY 1)
            SELECT (SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY n) FROM h),
                   (SELECT count(*) FROM h),
                   (SELECT count(*) FROM raw.fnb_product_snapshot
                    WHERE site = %(s)s AND category = %(c)s AND snapshot_date = %(d)s)
            """,
            {"s": site, "c": category, "d": snapshot_date},
        )
        median, days, today = cur.fetchone()
    return (float(median) if median is not None else None), days, today


def load_snapshot(conn, result: ParseResult, snapshot_date: date, run_id: str, source_file: str,
                  category_group: str | None = None) -> int:
    """Thay thế snapshot của (site, category, ngày) trong một transaction -> chạy lại không trùng."""
    extra = {"snapshot_date": snapshot_date, "_source_file": source_file, "_run_id": run_id,
             "category_group": category_group}
    rows = []
    for r in result.records:
        d = asdict(r)
        d["payload"] = Json(d["payload"], dumps=lambda o: json.dumps(o, ensure_ascii=False))
        d.update(extra)
        rows.append(tuple(d[c] for c in COLUMNS))
    with conn.cursor() as cur:
        cur.execute(
            "DELETE FROM raw.fnb_product_snapshot WHERE site = %s AND category = %s AND snapshot_date = %s",
            (result.site, result.category, snapshot_date),
        )
        if rows:
            execute_values(cur, f"INSERT INTO raw.fnb_product_snapshot ({', '.join(COLUMNS)}) VALUES %s", rows,
                           page_size=500)
        cur.execute(
            "SELECT count(*) FROM raw.fnb_product_snapshot WHERE site = %s AND category = %s AND snapshot_date = %s",
            (result.site, result.category, snapshot_date),
        )
        loaded = cur.fetchone()[0]
    conn.commit()
    return loaded


def write_log(conn, *, run_id: str, site: str, category: str, snapshot_date: date, started_at: datetime,
              status: str, crawl: dict | None = None, result: ParseResult | None = None,
              rows_loaded: int | None = None, error: str | None = None, partial: bool = False) -> None:
    crawl = crawl or {}
    offer = (result.offer_count if result else None) or crawl.get("offer_count")
    coverage = None
    if result is not None and offer:
        coverage = round(min(100.0, 100.0 * len(result.records) / offer), 1)
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO raw._ingestion_log (run_id, site, category, category_group, snapshot_date, started_at,
                crawl_seconds, actions, items_seen, offer_count, rows_extracted, rows_loaded, coverage_pct, raw_file,
                status, error, partial)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                run_id, site, category, crawl.get("group"), snapshot_date, started_at, crawl.get("seconds"),
                crawl.get("actions"), crawl.get("items_seen"), offer, len(result.records) if result else None,
                rows_loaded, coverage, crawl.get("file"), status, (error or "")[:2000] or None, partial,
            ),
        )
    conn.commit()

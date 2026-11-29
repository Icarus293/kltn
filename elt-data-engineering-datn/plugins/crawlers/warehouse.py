"""Nạp kết quả thu thập vào lớp raw của PostgreSQL warehouse."""

import json
from dataclasses import asdict
from datetime import date, datetime

from psycopg2.extras import Json, execute_values

from crawlers.base import CategoryResult

DDL = """
CREATE TABLE IF NOT EXISTS raw.market_product_snapshot (
    site            text        NOT NULL,
    category        text        NOT NULL,
    product_id      text        NOT NULL,
    snapshot_date   date        NOT NULL,
    product_name    text,
    brand           text,
    product_url     text,
    price           bigint,
    list_price      bigint,
    discount_pct    numeric(5,1),
    promo_type      text,
    promo_end       timestamp,
    in_stock        boolean,
    rating          numeric(3,1),
    rating_count    integer,
    sold_text       text,
    sold_qty        integer,
    payload         jsonb,
    _source_url     text,
    _run_id         text        NOT NULL,
    _loaded_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_market_snapshot_site_date
    ON raw.market_product_snapshot (site, snapshot_date, category);

CREATE TABLE IF NOT EXISTS raw._ingestion_log (
    run_id          text        NOT NULL,
    site            text        NOT NULL,
    category        text        NOT NULL,
    snapshot_date   date        NOT NULL,
    started_at      timestamptz NOT NULL,
    finished_at     timestamptz NOT NULL DEFAULT now(),
    pages_fetched   integer,
    offer_count     integer,
    rows_extracted  integer,
    rows_loaded     integer,
    coverage_pct    numeric(5,1),
    status          text        NOT NULL,   -- success | failed
    error           text
);
"""

COLUMNS = [
    "site", "category", "product_id", "snapshot_date", "product_name", "brand", "product_url",
    "price", "list_price", "discount_pct", "promo_type", "promo_end", "in_stock", "rating",
    "rating_count", "sold_text", "sold_qty", "payload", "_source_url", "_run_id",
]


def categories_done(conn, snapshot_date: date) -> set[tuple[str, str]]:
    """(website, danh mục) đã có lần thu thập thành công trong ngày."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT DISTINCT site, category FROM raw._ingestion_log WHERE status = 'success' AND snapshot_date = %s",
            (snapshot_date,),
        )
        return {(site, cat) for site, cat in cur.fetchall()}


def ensure_tables(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(DDL)
    conn.commit()


def load_snapshot(conn, result: CategoryResult, snapshot_date: date, run_id: str) -> int:
    """Thay thế snapshot của (site, category, ngày) trong một transaction -> chạy lại không trùng."""
    rows = []
    for r in result.records:
        d = asdict(r)
        rows.append((
            d["site"], d["category"], d["product_id"], snapshot_date, d["product_name"], d["brand"],
            d["product_url"], d["price"], d["list_price"], d["discount_pct"], d["promo_type"],
            d["promo_end"], d["in_stock"], d["rating"], d["rating_count"], d["sold_text"],
            d["sold_qty"], Json(d["payload"], dumps=lambda o: json.dumps(o, ensure_ascii=False)),
            d["source_url"], run_id,
        ))
    with conn.cursor() as cur:
        cur.execute(
            "DELETE FROM raw.market_product_snapshot WHERE site = %s AND category = %s AND snapshot_date = %s",
            (result.site, result.category, snapshot_date),
        )
        if rows:
            execute_values(
                cur,
                f"INSERT INTO raw.market_product_snapshot ({', '.join(COLUMNS)}) VALUES %s",
                rows,
                page_size=500,
            )
        cur.execute(
            "SELECT count(*) FROM raw.market_product_snapshot WHERE site = %s AND category = %s AND snapshot_date = %s",
            (result.site, result.category, snapshot_date),
        )
        loaded = cur.fetchone()[0]
    conn.commit()
    return loaded


def write_log(conn, *, run_id: str, site: str, category: str, snapshot_date: date, started_at: datetime,
              status: str, result: CategoryResult | None = None, rows_loaded: int | None = None,
              error: str | None = None) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO raw._ingestion_log (run_id, site, category, snapshot_date, started_at, pages_fetched,
                offer_count, rows_extracted, rows_loaded, coverage_pct, status, error)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                run_id, site, category, snapshot_date, started_at,
                result.pages_fetched if result else None,
                result.offer_count if result else None,
                len(result.records) if result else None,
                rows_loaded,
                result.coverage_pct if result else None,
                status,
                (error or "")[:2000] or None,
            ),
        )
    conn.commit()

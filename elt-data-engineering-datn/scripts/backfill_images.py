"""Bổ sung link ảnh sản phẩm (payload->>'image') cho dữ liệu đã nạp, bằng cách parse lại HTML gốc đã lưu.

Không cào lại website: chỉ đọc data/raw/fnb/snapshot_date=<ngày>/<web>/<danh mục>.html.gz rồi cập nhật cột payload
của raw.fnb_product_snapshot (đúng web, danh mục, mã sản phẩm, ngày). Chạy trong container scheduler:
    docker cp scripts/backfill_images.py elt-airflow-scheduler:/tmp/
    docker exec elt-airflow-scheduler python /tmp/backfill_images.py            # các ngày gần nhất (mặc định 3)
    docker exec elt-airflow-scheduler python /tmp/backfill_images.py --days 30 --dry-run
Sau đó chạy dbt cho dim_product_image và các model sau nó, rồi load_duckdb (DAG transform_only).
"""

import argparse
import glob
import gzip
import json
import os
import sys

sys.path.insert(0, "/opt/airflow/plugins")

from psycopg2.extras import execute_values  # noqa: E402

from fnb.registry import get_site  # noqa: E402

SITES = ["bachhoaxanh", "lottemart", "cooponline", "kingfoodmart", "sieuthigo", "lotteria", "dominos",
         "thecoffeehouse"]

RAW = "/opt/airflow/data/raw/fnb"


def connect():
    from airflow.providers.postgres.hooks.postgres import PostgresHook

    return PostgresHook(postgres_conn_id="postgres_warehouse").get_conn()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=3)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    days = sorted(glob.glob(f"{RAW}/snapshot_date=*"))[-args.days:]
    conn = None if args.dry_run else connect()
    for day_dir in days:
        day = day_dir.rsplit("=", 1)[-1]
        for site in SITES:
            module = get_site(site)
            rows = []
            for f in sorted(glob.glob(f"{day_dir}/{site}/*.html.gz")):
                category = os.path.basename(f)[: -len(".html.gz")]
                meta = f[: -len(".html.gz")] + ".json"
                slug = category
                if os.path.exists(meta):
                    try:
                        slug = json.load(open(meta, encoding="utf-8")).get("slug") or category
                    except ValueError:
                        pass
                with gzip.open(f, "rt", encoding="utf-8") as fh:
                    result = module.parse(fh.read(), category, slug)
                rows += [(site, category, r.product_id, day, r.payload.get("image"))
                         for r in result.records if r.payload.get("image")]
            print(f"{day} {site:16} {len(rows):>6} ảnh")
            if conn and rows:
                with conn.cursor() as cur:
                    execute_values(cur, """
                        UPDATE raw.fnb_product_snapshot s
                        SET payload = coalesce(s.payload, '{}'::jsonb) || jsonb_build_object('image', v.image)
                        FROM (VALUES %s) AS v(site, category, product_id, snapshot_date, image)
                        WHERE s.site = v.site AND s.category = v.category AND s.product_id = v.product_id
                          AND s.snapshot_date = v.snapshot_date::date""", rows, page_size=1000)
                conn.commit()
    if conn:
        conn.close()


if __name__ == "__main__":
    main()

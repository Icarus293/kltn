"""
Thu thập giá thực phẩm & đồ uống (siêu thị + chuỗi F&B) bằng Selenium, nạp vào raw.fnb_product_snapshot.

Luồng (mỗi website một nhánh song song về mặt logic):
    ensure_raw_tables -> list_targets -> crawl_site[website]      -> parse_load_site[website] -> summarize
                                         (Selenium, lưu HTML gốc)   (tách sản phẩm, nạp raw, ghi log)
- crawl_site: mở từng danh mục trên service selenium, cuộn / bấm "Xem thêm" đến khi đủ, lưu HTML gốc vào
  data/raw/fnb/snapshot_date=YYYY-MM-DD/<site>/<category>.html.gz. Chỉ 1 website cào cùng lúc vì
  selenium standalone có 1 phiên trình duyệt.
- parse_load_site: đọc HTML đã lưu (không cần mạng) -> parse -> nạp lại snapshot (site, danh mục, ngày)
  trong 1 transaction (idempotent) -> ghi raw._ingestion_log kèm thời gian cào, số thẻ, độ phủ.
  Sửa parser thì chạy lại bước này trên HTML cũ, không phải cào lại.

Lịch: bắt đầu 05:05, sau đó kiểm tra mỗi giờ đến 23:05. Mỗi (website, danh mục) chỉ thu thập 1 lần/ngày —
danh mục đã thành công trong ngày được bỏ qua; danh mục lỗi được thử lại ở lượt sau. Máy không bật 24/7 nên
ngày nào bật máy (từ 5h) là ngày đó có dữ liệu.

Trigger tay một phần: {"sites": ["lottemart"], "categories": ["thit_heo"]}; thu thập lại: {"force": true}
"""

import os
import time
from datetime import timedelta

import pendulum
from airflow.decorators import dag, task
from airflow.models.param import Param

VN_TZ = "Asia/Ho_Chi_Minh"
CATEGORIES_FILE = os.path.join(os.path.dirname(__file__), "..", "plugins", "fnb", "categories.yaml")
WAREHOUSE_CONN = "postgres_warehouse"


@dag(
    dag_id="crawl_fnb",
    start_date=pendulum.datetime(2026, 12, 1, tz=VN_TZ),
    schedule="5 5-23 * * *",  # 05:05 -> 23:05 mỗi giờ; danh mục đã có trong ngày sẽ bỏ qua
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 1, "retry_delay": timedelta(minutes=5)},
    params={
        "categories": Param([], type="array", description="Để trống = tất cả; ví dụ [\"thit_heo\"]"),
        "sites": Param([], type="array", description="Để trống = tất cả; ví dụ [\"lottemart\"]"),
        "force": Param(False, type="boolean", description="True = thu thập lại dù hôm nay đã có dữ liệu"),
    },
    tags=["ingestion", "web", "fnb", "selenium"],
)
def crawl_fnb():
    @task
    def ensure_raw_tables():
        from airflow.providers.postgres.hooks.postgres import PostgresHook
        from fnb.warehouse import ensure_tables

        with PostgresHook(postgres_conn_id=WAREHOUSE_CONN).get_conn() as conn:
            ensure_tables(conn)

    @task
    def list_targets(params=None) -> list[dict]:
        """Danh sách việc theo website: [{"site": ..., "categories": [{"code", "slug"}, ...]}, ...]."""
        import yaml
        from airflow.exceptions import AirflowSkipException
        from airflow.providers.postgres.hooks.postgres import PostgresHook
        from fnb.warehouse import categories_done

        with open(os.path.abspath(CATEGORIES_FILE), encoding="utf-8") as f:
            config = yaml.safe_load(f)
        want_cats = set(params.get("categories") or [])
        want_sites = set(params.get("sites") or [])
        today = pendulum.now(VN_TZ).date()
        done: set[tuple[str, str]] = set()
        if not params.get("force"):
            with PostgresHook(postgres_conn_id=WAREHOUSE_CONN).get_conn() as conn:
                done = categories_done(conn, today)

        targets, skipped = [], 0
        for site, cats in config.items():
            if want_sites and site not in want_sites:
                continue
            chosen = []
            for c in cats:
                if want_cats and c["code"] not in want_cats:
                    continue
                if (site, c["code"]) in done:
                    skipped += 1
                else:
                    chosen.append({"code": c["code"], "slug": c["slug"]})
            if chosen:
                targets.append({"site": site, "categories": chosen})

        if skipped:
            print(f"Bỏ qua {skipped} (website, danh mục) đã thu thập ngày {today}")
        if not targets:
            if (want_sites or want_cats) and not skipped:
                raise ValueError(f"Không có danh mục nào khớp: sites={want_sites}, categories={want_cats}")
            raise AirflowSkipException(f"Tất cả danh mục đã có dữ liệu ngày {today}")
        for t in targets:
            print(f"{t['site']}: {[c['code'] for c in t['categories']]}")
        return targets

    @task(max_active_tis_per_dagrun=1, execution_timeout=timedelta(minutes=90))
    def crawl_site(target: dict) -> dict:
        """Bước 1 – Extract: Selenium mở từng danh mục, tải đủ sản phẩm, lưu HTML gốc ra đĩa."""
        from fnb.base import Browser
        from fnb.registry import get_site
        from fnb.storage import save_page

        site = target["site"]
        module = get_site(site)
        pages = []
        with Browser(module.ORIGIN) as browser:
            for cat in target["categories"]:
                started = pendulum.now(VN_TZ)
                t0 = time.monotonic()
                entry = {"category": cat["code"], "slug": cat["slug"], "started_at": started.isoformat(),
                         "url": module.page_url(cat["slug"])}
                try:
                    html, stats = module.crawl(browser, cat["slug"])
                    entry.update(stats, seconds=round(time.monotonic() - t0, 1))
                    entry["file"] = save_page(site, cat["code"], started.date(), html, entry)
                    print(f"[OK] {site}/{cat['code']}: {stats} trong {entry['seconds']}s")
                except Exception as exc:  # lỗi một danh mục không chặn danh mục khác
                    entry.update(seconds=round(time.monotonic() - t0, 1), error=f"{type(exc).__name__}: {exc}"[:1000])
                    print(f"[LỖI] {site}/{cat['code']}: {entry['error']}")
                pages.append(entry)
        return {"site": site, "pages": pages}

    @task
    def parse_load_site(crawled: dict, run_id=None) -> list[dict]:
        """Bước 2 – Load: parse HTML đã lưu, nạp raw.fnb_product_snapshot, ghi raw._ingestion_log."""
        from airflow.providers.postgres.hooks.postgres import PostgresHook
        from fnb.registry import get_site
        from fnb.storage import load_page
        from fnb.warehouse import load_snapshot, write_log

        site = crawled["site"]
        module = get_site(site)
        summaries, errors = [], []
        with PostgresHook(postgres_conn_id=WAREHOUSE_CONN).get_conn() as conn:
            for page in crawled["pages"]:
                category = page["category"]
                started_at = pendulum.parse(page["started_at"])
                snapshot_date = started_at.date()
                log = dict(run_id=run_id, site=site, category=category, snapshot_date=snapshot_date,
                           started_at=started_at, crawl=page)
                try:
                    if page.get("error"):
                        raise RuntimeError(f"cào lỗi: {page['error']}")
                    result = module.parse(load_page(page["file"]), category, page["slug"])
                    if not result.records:
                        raise ValueError("không tách được sản phẩm nào (website đổi cấu trúc?)")
                    loaded = load_snapshot(conn, result, snapshot_date, run_id, page["file"])
                    if loaded != len(result.records):
                        raise ValueError(f"đối soát lệch: tách {len(result.records)} nhưng nạp {loaded}")
                except Exception as exc:
                    conn.rollback()
                    msg = f"{type(exc).__name__}: {exc}"
                    write_log(conn, **log, status="failed", error=msg)
                    errors.append(f"{category}: {msg}")
                    print(f"[LỖI] {site}/{category}: {msg}")
                    continue
                write_log(conn, **log, status="success", result=result, rows_loaded=loaded)
                s = {"site": site, "category": category, "rows": loaded, "seen": page.get("items_seen"),
                     "offer_count": result.offer_count or page.get("offer_count"),
                     "coverage_pct": result.coverage_pct, "seconds": page.get("seconds")}
                summaries.append(s)
                print(s)
        if errors:
            raise RuntimeError(f"{site}: {len(errors)} danh mục lỗi -> {errors}")
        return summaries

    @task
    def summarize(per_site: list[list[dict]] | None = None):
        rows = [s for site_rows in (per_site or []) if site_rows for s in site_rows]
        print(f"{'site':12} {'category':14} {'rows':>5} {'seen':>5} {'offers':>6} {'coverage':>9} {'giây':>6}")
        for s in rows:
            cov = f"{s['coverage_pct']}%" if s["coverage_pct"] is not None else "-"
            print(f"{s['site']:12} {s['category']:14} {s['rows']:>5} {str(s['seen']):>5} "
                  f"{str(s['offer_count']):>6} {cov:>9} {str(s['seconds']):>6}")
        print(f"Tổng: {sum(s['rows'] for s in rows)} sản phẩm, {len(rows)} (website, danh mục) thành công")

    targets = list_targets()
    ensure_raw_tables() >> targets
    crawled = crawl_site.expand(target=targets)
    summarize(parse_load_site.expand(crawled=crawled))


crawl_fnb()

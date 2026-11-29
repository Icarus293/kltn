"""
Thu thập giá sản phẩm điện máy – điện tử từ website bán lẻ, nạp vào raw.market_product_snapshot.

Luồng: tạo bảng raw (nếu chưa có) -> lập danh sách theo website -> mỗi website một task
(chạy song song giữa các website, tuần tự các danh mục trong cùng website để không dồn request)
-> tổng kết. Chạy lại trong cùng ngày thay thế snapshot của ngày đó (idempotent).

Lịch: kiểm tra mỗi giờ, nhưng mỗi (website, danh mục) chỉ thu thập 1 lần/ngày — danh mục đã có
lần chạy thành công trong ngày (theo raw._ingestion_log) sẽ được bỏ qua. Máy cá nhân không bật
24/7 nên cách này đảm bảo ngày nào mở máy là ngày đó có dữ liệu, ở lần kiểm tra đầu tiên.

Trigger tay một phần: Trigger DAG w/ config -> {"sites": ["fptshop"], "categories": ["tivi"]}
Thu thập lại dù hôm nay đã có dữ liệu: {"force": true}
"""

import os
from datetime import timedelta

import pendulum
from airflow.decorators import dag, task
from airflow.models.param import Param

VN_TZ = "Asia/Ho_Chi_Minh"
CATEGORIES_FILE = os.path.join(os.path.dirname(__file__), "..", "plugins", "crawlers", "categories.yaml")
WAREHOUSE_CONN = "postgres_warehouse"


@dag(
    dag_id="crawl_market_products",
    start_date=pendulum.datetime(2026, 11, 1, tz=VN_TZ),
    schedule="5 * * * *",  # phút 05 mỗi giờ; danh mục đã thu thập trong ngày sẽ bỏ qua
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 1, "retry_delay": timedelta(minutes=5)},
    params={
        "categories": Param([], type="array", description="Để trống = tất cả danh mục; ví dụ [\"may_giat\"]"),
        "sites": Param([], type="array", description="Để trống = tất cả website; ví dụ [\"fptshop\"]"),
        "force": Param(False, type="boolean", description="True = thu thập lại dù hôm nay đã có dữ liệu"),
    },
    tags=["ingestion", "web", "market"],
)
def crawl_market_products():
    @task
    def ensure_raw_tables():
        from airflow.providers.postgres.hooks.postgres import PostgresHook
        from crawlers.warehouse import ensure_tables

        with PostgresHook(postgres_conn_id=WAREHOUSE_CONN).get_conn() as conn:
            ensure_tables(conn)

    @task
    def list_targets(params=None) -> list[dict]:
        """Danh sách việc theo website: [{"site": ..., "categories": [{"code", "slug"}, ...]}, ...]."""
        import yaml
        from airflow.exceptions import AirflowSkipException
        from airflow.providers.postgres.hooks.postgres import PostgresHook
        from crawlers.warehouse import categories_done

        with open(os.path.abspath(CATEGORIES_FILE), encoding="utf-8") as f:
            config = yaml.safe_load(f)
        want_cats = set(params.get("categories") or [])
        want_sites = set(params.get("sites") or [])

        done: set[tuple[str, str]] = set()
        today = pendulum.now(VN_TZ).date()
        if not params.get("force"):
            with PostgresHook(postgres_conn_id=WAREHOUSE_CONN).get_conn() as conn:
                done = categories_done(conn, today)

        targets, skipped = [], []
        for site, cats in config.items():
            if want_sites and site not in want_sites:
                continue
            chosen = []
            for c in cats:
                if want_cats and c["code"] not in want_cats:
                    continue
                (skipped if (site, c["code"]) in done else chosen).append({"code": c["code"], "slug": c["slug"]})
            if chosen:
                targets.append({"site": site, "categories": chosen})

        if skipped:
            print(f"Bỏ qua {len(skipped)} (website, danh mục) đã thu thập ngày {today}")
        if not targets:
            if want_sites or want_cats:
                if not skipped:
                    raise ValueError(f"Không có danh mục nào khớp: sites={want_sites}, categories={want_cats}")
            raise AirflowSkipException(f"Tất cả danh mục đã có dữ liệu ngày {today}")
        for t in targets:
            print(f"{t['site']}: {[c['code'] for c in t['categories']]}")
        return targets

    @task(max_active_tis_per_dagrun=3, execution_timeout=timedelta(minutes=90))
    def crawl_site(target: dict, run_id=None, params=None) -> list[dict]:
        """Thu thập lần lượt các danh mục của một website; lỗi ở một danh mục không chặn danh mục khác."""
        from airflow.providers.postgres.hooks.postgres import PostgresHook
        from crawlers.registry import get_crawler
        from crawlers.warehouse import categories_done, load_snapshot, write_log

        site = target["site"]
        hook = PostgresHook(postgres_conn_id=WAREHOUSE_CONN)
        crawler = get_crawler(site)
        summaries, errors = [], []

        with hook.get_conn() as conn:
            today = pendulum.now(VN_TZ).date()
            # Lần thử lại (retry) không thu thập lại các danh mục đã thành công trong ngày
            already = set() if params.get("force") else categories_done(conn, today)
            for cat in target["categories"]:
                category = cat["code"]
                if (site, category) in already:
                    continue
                started_at = pendulum.now(VN_TZ)
                snapshot_date = started_at.date()
                try:
                    result = crawler.crawl_category(category, cat["slug"])
                    if not result.records:
                        raise ValueError("không trích xuất được sản phẩm nào (website đổi cấu trúc?)")
                    loaded = load_snapshot(conn, result, snapshot_date, run_id)
                    if loaded != len(result.records):
                        raise ValueError(f"đối soát lệch: trích xuất {len(result.records)} nhưng nạp {loaded}")
                except Exception as exc:
                    conn.rollback()
                    msg = f"{type(exc).__name__}: {exc}"
                    write_log(conn, run_id=run_id, site=site, category=category, snapshot_date=snapshot_date,
                              started_at=started_at, status="failed", error=msg)
                    errors.append(f"{category}: {msg}")
                    print(f"[LỖI] {site}/{category}: {msg}")
                    continue
                write_log(conn, run_id=run_id, site=site, category=category, snapshot_date=snapshot_date,
                          started_at=started_at, status="success", result=result, rows_loaded=loaded)
                s = {"site": site, "category": category, "rows": loaded, "pages": result.pages_fetched,
                     "offer_count": result.offer_count, "coverage_pct": result.coverage_pct}
                summaries.append(s)
                print(s)

        if errors:
            raise RuntimeError(f"{site}: {len(errors)} danh mục lỗi -> {errors}")
        return summaries

    @task
    def summarize(per_site: list[list[dict]]):
        rows = [s for site_rows in per_site for s in site_rows]
        print(f"{'site':14} {'category':14} {'rows':>6} {'pages':>6} {'offers':>7} {'coverage':>9}")
        for s in rows:
            cov = f"{s['coverage_pct']}%" if s["coverage_pct"] is not None else "-"
            print(f"{s['site']:14} {s['category']:14} {s['rows']:>6} {s['pages']:>6} {str(s['offer_count']):>7} {cov:>9}")
        print(f"Tổng: {sum(s['rows'] for s in rows)} sản phẩm, {len(rows)} (website, danh mục)")

    targets = list_targets()
    ensure_raw_tables() >> targets
    summarize(crawl_site.expand(target=targets))


crawl_market_products()

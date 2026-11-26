"""
Thu thập giá sản phẩm điện máy – điện tử từ website bán lẻ, nạp vào raw.market_product_snapshot.

Luồng: tạo bảng raw (nếu chưa có) -> liệt kê (website, danh mục) -> thu thập + nạp từng danh mục
-> tổng kết. Mỗi danh mục chạy tuần tự (max_active_tis_per_dagrun=1) để không dồn request vào website.
Chạy lại trong cùng ngày thay thế snapshot của ngày đó (idempotent).

Lịch: kiểm tra mỗi giờ, nhưng mỗi (website, danh mục) chỉ thu thập 1 lần/ngày — danh mục đã có
lần chạy thành công trong ngày (theo raw._ingestion_log) sẽ được bỏ qua. Máy cá nhân không bật
24/7 nên cách này đảm bảo ngày nào mở máy là ngày đó có dữ liệu, ở lần kiểm tra đầu tiên.

Trigger tay chỉ vài danh mục: Trigger DAG w/ config -> {"categories": ["may_giat", "tivi"]}
Thu thập lại dù hôm nay đã có dữ liệu: {"force": true}
"""

import os
from datetime import timedelta

import pendulum
from airflow.decorators import dag, task
from airflow.models.param import Param

VN_TZ = "Asia/Ho_Chi_Minh"
CATEGORIES_FILE = os.path.join(os.path.dirname(__file__), "..", "plugins", "crawlers", "categories.yaml")


def _crawler_for(site: str):
    from crawlers.dienmayxanh import DienMayXanhCrawler

    registry = {"dienmayxanh": DienMayXanhCrawler}
    return registry[site]()


@dag(
    dag_id="crawl_market_products",
    start_date=pendulum.datetime(2026, 11, 1, tz=VN_TZ),
    schedule="5 * * * *",  # phút 05 mỗi giờ; danh mục đã thu thập trong ngày sẽ bỏ qua
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 1, "retry_delay": timedelta(minutes=5)},
    params={
        "categories": Param([], type="array", description="Để trống = tất cả danh mục; ví dụ [\"may_giat\"]"),
        "sites": Param([], type="array", description="Để trống = tất cả website"),
        "force": Param(False, type="boolean", description="True = thu thập lại dù hôm nay đã có dữ liệu"),
    },
    tags=["ingestion", "web", "market"],
)
def crawl_market_products():
    @task
    def ensure_raw_tables():
        from airflow.providers.postgres.hooks.postgres import PostgresHook
        from crawlers.warehouse import ensure_tables

        with PostgresHook(postgres_conn_id="postgres_warehouse").get_conn() as conn:
            ensure_tables(conn)

    @task
    def list_targets(params=None) -> list[dict]:
        import yaml

        with open(os.path.abspath(CATEGORIES_FILE), encoding="utf-8") as f:
            config = yaml.safe_load(f)
        want_cats = set(params.get("categories") or [])
        want_sites = set(params.get("sites") or [])
        targets = [
            {"site": site, "category": c["code"], "slug": c["slug"]}
            for site, cats in config.items()
            if not want_sites or site in want_sites
            for c in cats
            if not want_cats or c["code"] in want_cats
        ]
        if not targets:
            raise ValueError(f"Không có danh mục nào khớp: sites={want_sites}, categories={want_cats}")

        if not params.get("force"):
            from airflow.exceptions import AirflowSkipException
            from airflow.providers.postgres.hooks.postgres import PostgresHook

            today = pendulum.now(VN_TZ).date()
            done = {
                (site, cat)
                for site, cat in PostgresHook(postgres_conn_id="postgres_warehouse").get_records(
                    "SELECT DISTINCT site, category FROM raw._ingestion_log "
                    "WHERE status = 'success' AND snapshot_date = %s",
                    parameters=(today,),
                )
            }
            skipped = [t for t in targets if (t["site"], t["category"]) in done]
            targets = [t for t in targets if (t["site"], t["category"]) not in done]
            if skipped:
                print(f"Bỏ qua {len(skipped)} danh mục đã thu thập ngày {today}: "
                      f"{[t['category'] for t in skipped]}")
            if not targets:
                raise AirflowSkipException(f"Tất cả danh mục đã có dữ liệu ngày {today}")

        print(f"{len(targets)} danh mục cần thu thập: {[(t['site'], t['category']) for t in targets]}")
        return targets

    @task(max_active_tis_per_dagrun=1, execution_timeout=timedelta(minutes=30))
    def crawl_and_load(target: dict, run_id=None) -> dict:
        from airflow.providers.postgres.hooks.postgres import PostgresHook
        from crawlers.warehouse import load_snapshot, write_log

        started_at = pendulum.now(VN_TZ)
        snapshot_date = started_at.date()
        site, category = target["site"], target["category"]
        hook = PostgresHook(postgres_conn_id="postgres_warehouse")
        with hook.get_conn() as conn:
            try:
                result = _crawler_for(site).crawl_category(category, target["slug"])
                if not result.records:
                    raise ValueError(f"{site}/{category}: không trích xuất được sản phẩm nào (website đổi cấu trúc?)")
                loaded = load_snapshot(conn, result, snapshot_date, run_id)
                if loaded != len(result.records):
                    raise ValueError(f"Đối soát lệch: trích xuất {len(result.records)} nhưng nạp {loaded}")
            except Exception as exc:
                conn.rollback()
                write_log(conn, run_id=run_id, site=site, category=category, snapshot_date=snapshot_date,
                          started_at=started_at, status="failed", error=f"{type(exc).__name__}: {exc}")
                raise
            write_log(conn, run_id=run_id, site=site, category=category, snapshot_date=snapshot_date,
                      started_at=started_at, status="success", result=result, rows_loaded=loaded)

        summary = {
            "site": site, "category": category, "rows": loaded, "pages": result.pages_fetched,
            "offer_count": result.offer_count, "coverage_pct": result.coverage_pct,
        }
        print(summary)
        return summary

    @task
    def summarize(summaries: list[dict]):
        total = sum(s["rows"] for s in summaries)
        print(f"{'site':12} {'category':14} {'rows':>6} {'pages':>6} {'offers':>7} {'coverage':>9}")
        for s in summaries:
            print(f"{s['site']:12} {s['category']:14} {s['rows']:>6} {s['pages']:>6} "
                  f"{str(s['offer_count']):>7} {str(s['coverage_pct']) + '%':>9}")
        print(f"Tổng: {total} sản phẩm, {len(summaries)} danh mục")

    targets = list_targets()
    ensure_raw_tables() >> targets
    summarize(crawl_and_load.expand(target=targets))


crawl_market_products()

"""
Thu thập giá thực phẩm & đồ uống (siêu thị + chuỗi F&B) bằng Selenium, nạp vào raw.fnb_product_snapshot.

Luồng (mỗi website một nhánh song song về mặt logic):
    ensure_raw_tables -> list_targets -> crawl_site[website]      -> parse_load_site[website] -> summarize
                                         (Selenium, lưu HTML gốc)   (tách sản phẩm, nạp raw, ghi log)
                                                                                   └-> has_new_data -> dbt_seed
                                                     -> dbt_run -> dbt_test -> dbt_docs_generate
                                                                           └-> load_duckdb (marts -> fnb_marts.duckdb)
- crawl_site: mở từng danh mục trên service selenium, cuộn / bấm "Xem thêm" đến khi đủ, lưu HTML gốc vào
  data/raw/fnb/snapshot_date=YYYY-MM-DD/<site>/<category>.html.gz. Tối đa 3 website cào cùng lúc
  (selenium cho 3 phiên); mỗi website một trình duyệt, tuần tự từng trang.
- parse_load_site: đọc HTML đã lưu (không cần mạng) -> parse -> nạp lại snapshot (site, danh mục, ngày)
  trong 1 transaction (idempotent) -> ghi raw._ingestion_log kèm thời gian cào, số thẻ, độ phủ.
  Sửa parser thì chạy lại bước này trên HTML cũ, không phải cào lại.

Lịch: bắt đầu 05:05, sau đó kiểm tra mỗi giờ đến 23:05. Mỗi (website, danh mục) chỉ thu thập 1 lần/ngày —
danh mục đã thành công trong ngày được bỏ qua; danh mục lỗi được thử lại ở lượt sau. Máy không bật 24/7 nên
ngày nào bật máy (từ 5h) là ngày đó có dữ liệu.

Bước Transform (dbt, staging -> intermediate -> marts) chỉ chạy khi lượt này nạp được dữ liệu mới
(has_new_data); các lượt kiểm tra mỗi giờ không có gì mới thì bỏ qua. Một website hỏng toàn bộ vẫn không
chặn dbt chạy trên dữ liệu của các website còn lại. dbt_test lỗi -> task đỏ, không sinh tài liệu lineage.

Trigger tay một phần: {"sites": ["lottemart"], "categories": ["thit_heo"]}; thu thập lại: {"force": true}
Quay demo: {"show_browser": true} -> Chrome hiện giao diện, xem trực tiếp tại http://localhost:7900 (mật khẩu
mặc định của image Selenium: secret); nên chọn 1 website ở ô sites để chỉ có 1 cửa sổ.
"""

import os
import time
from datetime import timedelta

import pendulum
from airflow.decorators import dag, task
from airflow.models.param import Param
from airflow.operators.bash import BashOperator
from fnb.alerts import task_failure_alert

VN_TZ = "Asia/Ho_Chi_Minh"
CATEGORIES_FILE = os.path.join(os.path.dirname(__file__), "..", "plugins", "fnb", "categories.yaml")
WAREHOUSE_CONN = "postgres_warehouse"
# dbt cài package (dbt_utils) vào /tmp -> mất khi container khởi động lại: chỉ cài khi chưa có
DBT = "cd $DBT_PROJECT_DIR && ([ -d /tmp/dbt_packages/dbt_utils ] || dbt deps) && dbt"
# File DuckDB cho dashboard (tách khỏi replica.duckdb của DAG smoke test)
DUCKDB_MARTS_PATH = os.path.join(os.path.dirname(os.environ.get("DUCKDB_PATH", "/opt/airflow/datawarehouse/duckdb/x")),
                                 "fnb_marts.duckdb")


@dag(
    dag_id="crawl_fnb",
    start_date=pendulum.datetime(2026, 12, 1, tz=VN_TZ),
    schedule="5 5-23 * * *",  # 05:05 -> 23:05 mỗi giờ; danh mục đã có trong ngày sẽ bỏ qua
    catchup=False,
    max_active_runs=1,
    # tác vụ lỗi (sau khi hết lần thử lại) -> gửi Telegram (fnb/alerts.py; chưa cấu hình thì chỉ ghi log)
    default_args={"retries": 1, "retry_delay": timedelta(minutes=5), "on_failure_callback": task_failure_alert},
    params={
        "categories": Param([], type=["null", "array"],
                            description="Để trống = tất cả danh mục. Mỗi dòng một mã, ví dụ: thit"),
        "sites": Param([], type=["null", "array"],
                       description="Để trống = tất cả website. Mỗi dòng một tên: lottemart / bachhoaxanh / lotteria"),
        "force": Param(False, type="boolean", description="True = thu thập lại dù hôm nay đã có dữ liệu"),
        "show_browser": Param(False, type="boolean",
                              description="True = hiện trình duyệt để quay demo (xem tại http://localhost:7900); "
                                          "chạy chậm hơn, nên chọn 1 website"),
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
                    chosen.append({"code": c["code"], "slug": c["slug"], "group": c.get("group")})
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

    # 3 website cào song song (service selenium cho 3 phiên); mỗi website vẫn tuần tự từng trang, nghỉ PAGE_DELAY
    @task(max_active_tis_per_dagrun=3, execution_timeout=timedelta(minutes=150))  # GO! ~60–90 phút
    def crawl_site(target: dict, params=None) -> dict:
        """Bước 1 – Extract: Selenium mở từng danh mục, tải đủ sản phẩm, lưu HTML gốc ra đĩa."""
        from fnb.base import Browser
        from fnb.registry import get_site
        from fnb.storage import save_page

        site = target["site"]
        module = get_site(site)
        pages = []
        demo = bool((params or {}).get("show_browser"))
        # chế độ demo: hiện trình duyệt và tải cả ảnh cho dễ nhìn
        with Browser(module.ORIGIN, block_images=getattr(module, "BLOCK_IMAGES", False) and not demo,
                     headless=not demo) as browser:
            for cat in target["categories"]:
                started = pendulum.now(VN_TZ)
                t0 = time.monotonic()
                entry = {"category": cat["code"], "slug": cat["slug"], "group": cat.get("group"),
                         "started_at": started.isoformat(), "url": module.page_url(cat["slug"])}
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

    # all_done: một website cào lỗi (vd. trình duyệt bị đóng) không chặn việc nạp các website còn lại;
    # chỉ tạo bản parse cho các website cào xong (website lỗi không có kết quả để parse).
    @task(trigger_rule="all_done")
    def parse_load_site(crawled: dict, run_id=None) -> dict:
        """Bước 2 – Load: parse HTML đã lưu, nạp raw.fnb_product_snapshot, ghi raw._ingestion_log.

        Danh mục không tải được / trang trống / không tách được sản phẩm -> ghi `skipped` kèm lý do rồi chạy
        tiếp, task vẫn thành công (lượt giờ sau thử lại, tối đa 2 lần bỏ qua mỗi ngày). Task chỉ lỗi khi
        TẤT CẢ danh mục của lượt đều không lấy được VÀ trong ngày website chưa có dữ liệu nào – dấu hiệu
        website đổi cấu trúc hoặc chặn truy cập (lượt thử lại vài danh mục còn thiếu mà lỗi thì không báo đỏ).
        """
        from airflow.providers.postgres.hooks.postgres import PostgresHook
        from fnb.registry import get_site
        from fnb.storage import load_page
        from fnb.warehouse import load_snapshot, write_log

        site = crawled["site"]
        module = get_site(site)
        summaries, skipped = [], []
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
                    loaded = load_snapshot(conn, result, snapshot_date, run_id, page["file"], page.get("group"))
                    if loaded != len(result.records):
                        raise ValueError(f"đối soát lệch: tách {len(result.records)} nhưng nạp {loaded}")
                except Exception as exc:  # bỏ qua danh mục này, không làm hỏng cả task
                    conn.rollback()
                    msg = f"{type(exc).__name__}: {exc}".strip()
                    write_log(conn, **log, status="skipped", error=msg)
                    skipped.append({"site": site, "category": category, "reason": msg[:200]})
                    print(f"[BỎ QUA] {site}/{category}: {msg}")
                    continue
                write_log(conn, **log, status="success", result=result, rows_loaded=loaded)
                s = {"site": site, "category": category, "rows": loaded, "seen": page.get("items_seen"),
                     "offer_count": result.offer_count or page.get("offer_count"),
                     "coverage_pct": result.coverage_pct, "seconds": page.get("seconds")}
                summaries.append(s)
                print(s)
        if skipped and not summaries:
            # Lượt thử lại trong ngày chỉ cào các danh mục còn thiếu. Nếu hôm nay website đã có dữ liệu từ lượt
            # trước thì vài danh mục lỗi không phải dấu hiệu website hỏng -> chỉ ghi skipped, task vẫn thành công.
            day = pendulum.parse(crawled["pages"][0]["started_at"]).date()
            already = PostgresHook(postgres_conn_id=WAREHOUSE_CONN).get_first(
                "select count(*) from raw.fnb_product_snapshot where site = %s and snapshot_date = %s",
                parameters=(site, day))[0]
            if already:
                print(f"[CẢNH BÁO] {site}: lượt này không lấy được danh mục nào ({len(skipped)} bị bỏ qua), "
                      f"nhưng ngày {day} đã có {already} dòng từ lượt trước -> không báo lỗi.")
            else:
                raise RuntimeError(f"{site}: không lấy được danh mục nào ({len(skipped)} bị bỏ qua) – "
                                   f"kiểm tra website có đổi cấu trúc / chặn truy cập không. "
                                   f"Lý do đầu: {skipped[0]['reason']}")
        return {"site": site, "loaded": summaries, "skipped": skipped}

    @task(trigger_rule="all_done")
    def summarize(per_site: list[dict] | None = None):
        results = [r for r in (per_site or []) if r]
        rows = [s for r in results for s in r["loaded"]]
        skipped = [s for r in results for s in r["skipped"]]
        print(f"{'site':12} {'category':28} {'rows':>5} {'seen':>5} {'offers':>6} {'coverage':>9} {'giây':>6}")
        for s in rows:
            cov = f"{s['coverage_pct']}%" if s["coverage_pct"] is not None else "-"
            print(f"{s['site']:12} {s['category']:28} {s['rows']:>5} {str(s['seen']):>5} "
                  f"{str(s['offer_count']):>6} {cov:>9} {str(s['seconds']):>6}")
        print(f"Tổng: {sum(s['rows'] for s in rows)} sản phẩm, {len(rows)} (website, danh mục) thành công, "
              f"{len(skipped)} bị bỏ qua")
        for s in skipped:
            print(f"[BỎ QUA] {s['site']}/{s['category']}: {s['reason']}")

    # ignore_downstream_trigger_rules=False: chỉ bỏ qua nhánh dbt theo luật thông thường, để send_digest
    # (trigger_rule none_failed) vẫn chạy ở các lượt không có dữ liệu mới
    @task.short_circuit(trigger_rule="all_done", ignore_downstream_trigger_rules=False)
    def has_new_data(run_id=None) -> bool:
        """Cổng vào bước Transform: chạy dbt khi lượt này nạp thành công ít nhất 1 (website, danh mục).

        trigger_rule=all_done: đợi mọi website parse xong, kể cả khi một website lỗi toàn bộ.
        Trả False (không có gì mới, vd. lượt kiểm tra mỗi giờ) -> bỏ qua toàn bộ task dbt phía sau.
        """
        from airflow.providers.postgres.hooks.postgres import PostgresHook

        n = PostgresHook(postgres_conn_id=WAREHOUSE_CONN).get_first(
            "select count(*) from raw._ingestion_log where run_id = %s and status = 'success'", parameters=(run_id,)
        )[0]
        print(f"Lượt {run_id}: {n} (website, danh mục) nạp thành công")
        return n > 0

    @task(retries=3, retry_delay=timedelta(seconds=30))
    def load_duckdb():
        """Bước 5 – chép tầng marts (đã qua dbt_test) sang file DuckDB cho dashboard đọc.

        Retry: file DuckDB đang bị chương trình khác mở (vd. DBeaver) thì không thay được -> thử lại.
        """
        from airflow.providers.postgres.hooks.postgres import PostgresHook
        from fnb.replica import export_schema

        c = PostgresHook.get_connection(WAREHOUSE_CONN)
        counts = export_schema(
            dict(host=c.host, port=c.port or 5432, dbname=c.schema, user=c.login, password=c.password),
            DUCKDB_MARTS_PATH,
        )
        for t, n in counts.items():
            print(f"marts.{t:24} {n:>8} dòng")
        print(f"Đã ghi {len(counts)} bảng vào {DUCKDB_MARTS_PATH}")

    @task(trigger_rule="all_done")
    def check_anomalies():
        """Giám sát cấu trúc website theo số lượng: danh mục hôm nay < 50% trung vị 7 ngày, hoặc đã bỏ cuộc
        (lỗi 2 lần) dù các ngày trước vẫn có dữ liệu -> Telegram. Mỗi danh mục báo tối đa 1 lần/ngày.
        Chạy cả khi lượt này lỗi (all_done) – chính lúc đó cần cảnh báo nhất."""
        from airflow.providers.postgres.hooks.postgres import PostgresHook
        from fnb.alerts import alert_anomalies

        with PostgresHook(postgres_conn_id=WAREHOUSE_CONN).get_conn() as conn:
            n = alert_anomalies(conn, pendulum.now(VN_TZ).date())
        print(n)

    # none_failed: chạy cả ở các lượt mỗi giờ không có dữ liệu mới (load_duckdb bị bỏ qua) – để tới 9h vẫn gửi
    # được bản tin dù không còn gì để thu thập; KHÔNG chạy khi dbt_test / load_duckdb lỗi (dữ liệu chưa tin được).
    @task(trigger_rule="none_failed")
    def send_digest():
        """Bản tin giá trong ngày: 1 lần/ngày, khi mọi danh mục đã xong hoặc từ 9h sáng (ghi rõ chỗ còn thiếu)."""
        from airflow.providers.postgres.hooks.postgres import PostgresHook
        from fnb.alerts import send_digest as send

        now = pendulum.now(VN_TZ)
        with PostgresHook(postgres_conn_id=WAREHOUSE_CONN).get_conn() as conn:
            send(conn, now.date(), now.hour)

    targets = list_targets()
    ensure_raw_tables() >> targets
    crawled = crawl_site.expand(target=targets)
    loaded = parse_load_site.expand(crawled=crawled)
    summarize(loaded)
    loaded >> check_anomalies()

    # Bước 3–4 – Transform + kiểm thử (dbt): seed bảng tra cứu -> run 3 tầng -> test -> tài liệu lineage
    dbt_seed = BashOperator(task_id="dbt_seed", bash_command=f"{DBT} seed")
    dbt_run = BashOperator(task_id="dbt_run", bash_command=f"{DBT} run", execution_timeout=timedelta(minutes=30))
    dbt_test = BashOperator(task_id="dbt_test", bash_command=f"{DBT} test", execution_timeout=timedelta(minutes=30))
    dbt_docs = BashOperator(task_id="dbt_docs_generate", bash_command=f"{DBT} docs generate --static")
    duck = load_duckdb()
    loaded >> has_new_data() >> dbt_seed >> dbt_run >> dbt_test >> [dbt_docs, duck]
    duck >> send_digest()


crawl_fnb()

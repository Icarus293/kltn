"""Crawl trang menu cua chuoi F&B bang Selenium, luu HTML goc vao tang raw."""
import gzip
import json
import os
import re
from datetime import timedelta
from pathlib import Path

import pendulum
from airflow.decorators import dag, task

SELENIUM_URL = os.getenv("SELENIUM_URL", "http://selenium:4444")
RAW_DIR = Path(os.getenv("RAW_DIR", "/opt/airflow/data/raw"))
TZ = "Asia/Ho_Chi_Minh"
PRICE = re.compile(r"\d{1,3}(?:[.,]\d{3})+\s*[₫đ]")

# Them web moi o day, sau khi da doc robots.txt cua web do.
# Dang test: chi bat 1 link, cac link khac de comment.
SITES = [
    # {"site": "bachhoaxanh", "url": "https://www.bachhoaxanh.com/thit-heo"},  # da test 02/12: 11 san pham
    # {"site": "winmart", "url": "https://winmart.vn/"},            # robots.txt cam /_next/, can kiem tra truoc
    # {"site": "lottemart", "url": "https://www.lottemart.vn/vi-nsg/category/thit-heo-c276"},  # da test 02/12: 50 san pham
    # {"site": "thecoffeehouse", "url": "https://thecoffeehouse.com/"},  # phai chon phuong thuc dat hang/dia chi moi thay menu
    # {"site": "phuclong", "url": "https://phuclong.com.vn/"},      # robots.txt cam /_next/, can kiem tra truoc
    # {"site": "kfc", "url": "https://kfcvietnam.com.vn/"},         # trang trang trong Chrome headless
    {"site": "lotteria", "url": "https://www.lotteria.vn/menu"},
    # Danh sach ban dau trong file:
    # {"site": "dominos", "url": "https://dominos.vn/product-listing"},
    # {"site": "jollibee", "url": "https://jollibee.com.vn/ga-gion-vui-ve.html"},
    # {"site": "pizzahut", "url": "https://pizzahut.vn/"},
]


@dag(
    dag_id="crawl_fnb",
    schedule="0 6 * * *",
    start_date=pendulum.datetime(2026, 12, 1, tz=TZ),
    catchup=False,
    max_active_runs=1,
    max_active_tasks=1,  # selenium standalone mac dinh chi co 1 session
    default_args={"retries": 2, "retry_delay": timedelta(minutes=5)},
    tags=["crawl", "fnb"],
)
def crawl_fnb():
    @task(execution_timeout=timedelta(minutes=5))
    def crawl(target: dict) -> dict:
        # import trong task de DAG parse nhanh
        from selenium import webdriver
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait

        opts = webdriver.ChromeOptions()
        opts.add_argument("--headless=new")
        opts.add_argument("--window-size=1366,900")
        driver = webdriver.Remote(command_executor=SELENIUM_URL, options=opts)
        try:
            driver.set_page_load_timeout(60)
            driver.get(target["url"])
            WebDriverWait(driver, 30).until(
                lambda d: PRICE.search(d.find_element(By.TAG_NAME, "body").text),
                message=f"Khong thay gia tren {target['url']}",
            )
            html = driver.page_source
            price_count = len(PRICE.findall(driver.find_element(By.TAG_NAME, "body").text))
        finally:
            driver.quit()  # khong quit thi session bi treo

        now = pendulum.now(TZ)
        out_dir = RAW_DIR / f"snapshot_date={now.to_date_string()}"
        out_dir.mkdir(parents=True, exist_ok=True)
        out = out_dir / f"{target['site']}.html.gz"
        with gzip.open(out, "wt", encoding="utf-8") as f:
            f.write(html)

        meta = {
            **target,
            "crawled_at": now.to_iso8601_string(),
            "file": str(out),
            "price_count": price_count,
        }
        (out_dir / f"{target['site']}.json").write_text(
            json.dumps(meta, ensure_ascii=False), encoding="utf-8"
        )
        return meta  # chi tra metadata qua XCom, khong tra HTML

    crawl.expand(target=SITES)


crawl_fnb()

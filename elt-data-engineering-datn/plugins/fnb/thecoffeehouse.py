"""Adapter The Coffee House (chuỗi cà phê – F&B).

Cấu trúc (khảo sát 05/12/2026): Nuxt.js; menu tải phía trình duyệt từ api.thecoffeehouse.com. Trang /order
hiện đủ menu kèm giá mà không cần đăng nhập hay chọn địa chỉ (giá menu online mặc định). robots.txt: 404
(không có luật). Trang có reCAPTCHA v3 ẩn (chỉ dùng cho đăng nhập / đặt hàng) – crawler chỉ xem menu,
không tương tác với CAPTCHA; nếu menu không hiện thì dừng, không né.

Mỗi nhóm món là một khối .category-section, tiêu đề h1 ("Cà Phê Phin", "Trà Sữa"...); món:
.tch-product__content-v1 > h4 (tên) + .tch-price-wrapper span (giá bán, có thể kèm giá gốc).
Một món có thể nằm ở nhiều nhóm ("Món Mới Phải Thử" + nhóm chính): giữ một dòng, đủ danh sách nhóm.
Không có mã món trong trang -> mã = tên chuẩn hóa (bỏ dấu, gạch nối).
"""

import re
import unicodedata

from bs4 import BeautifulSoup

from fnb.base import Browser, ParseResult, ProductRecord, discount_pct, image_url

SITE = "thecoffeehouse"
ORIGIN = "https://thecoffeehouse.com"
CARD_CSS = ".tch-product__content-v1"
PRICE = re.compile(r"(\d{1,3}(?:[.,]\d{3})+|\d+)\s*đ")


def page_url(slug: str) -> str:
    return f"{ORIGIN}/{slug}"


def crawl(browser: Browser, slug: str) -> tuple[str, dict]:
    browser.open(page_url(slug), CARD_CSS)
    seen, rounds = browser.scroll_until(CARD_CSS)
    return browser.html, {"items_seen": seen, "actions": rounds}


def _slug(text: str) -> str:
    t = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def parse(html: str, category: str, slug: str) -> ParseResult:
    soup = BeautifulSoup(html, "lxml")
    records: dict[str, ProductRecord] = {}
    for section in soup.select(".category-section"):
        h1 = section.find("h1")
        group = h1.get_text(" ", strip=True) if h1 else None
        for card in section.select(CARD_CSS):
            h4 = card.find("h4")
            if not h4:
                continue
            name = h4.get_text(" ", strip=True)
            pid = _slug(name)
            prices = [int(re.sub(r"\D", "", m.group(1)))
                      for m in PRICE.finditer(card.select_one(".tch-price-wrapper").get_text(" ")
                                              if card.select_one(".tch-price-wrapper") else "")]
            if not pid or not prices:
                continue
            if pid in records:                       # món đã gặp ở nhóm khác -> thêm tên nhóm
                if group and group not in records[pid].payload["groups"]:
                    records[pid].payload["groups"].append(group)
                continue
            price = min(prices)
            list_price = max(prices)
            records[pid] = ProductRecord(
                site=SITE,
                category=category,
                product_id=pid,
                product_name=name,
                product_url=page_url(slug),
                price=price,
                list_price=list_price,
                discount_pct=discount_pct(price, list_price),
                group_name=group,
                payload={"groups": [group] if group else [], "image": image_url(card, ORIGIN, max_up=1)},
            )
    # nhóm chính = nhóm đầu tiên không phải nhóm quảng bá ("Món Mới Phải Thử")
    for r in records.values():
        main = [g for g in r.payload["groups"] if not re.search(r"Món Mới|Phải Thử", g or "")]
        r.group_name = main[0] if main else r.group_name
    return ParseResult(SITE, category, list(records.values()), offer_count=None)

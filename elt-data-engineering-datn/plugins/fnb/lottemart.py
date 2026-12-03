"""Adapter Lotte Mart.

Cấu trúc (khảo sát 03/12/2026): Next.js, sản phẩm tải qua /v1/p/mart/es/<kho>/products/search.
Trang danh mục ghi tổng số ("81 sản phẩm"); hiện sẵn ~50, cuộn xuống tải tiếp đến đủ -> tính được độ phủ.
URL có mã kho/khu vực `vi-nsg` (giá áp theo kho này). robots.txt rỗng (không cấm đường dẫn nào).

Thẻ: div.field-name > a[href="/vi-nsg/product/<slug>-<mã vạch>-p<id>"]; khối .info có
.field-price-old (giá gốc), .field-price (".lbl-discount" + giá bán), .lbl-rating, "Đánh giá: N",
.lbl-viewed ("575 Lượt xem").
"""

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from fnb.base import Browser, ParseResult, ProductRecord, discount_pct, parse_money

SITE = "lottemart"
ORIGIN = "https://www.lottemart.vn"
STORE = "vi-nsg"
CARD_CSS = "div.field-name a"
TOTAL = re.compile(r"(\d[\d.]*)\s*sản phẩm")


def page_url(slug: str) -> str:
    return f"{ORIGIN}/{STORE}/category/{slug}"


def _total(text: str) -> int | None:
    m = TOTAL.search(text)
    return int(m.group(1).replace(".", "")) if m else None


def crawl(browser: Browser, slug: str) -> tuple[str, dict]:
    browser.open(page_url(slug), CARD_CSS)
    total = _total(browser.body_text())
    # mỗi lần cuộn tải thêm ~50 sản phẩm; nhóm lớn (bánh kẹo ~1.900) cần ~40 lần
    max_rounds = max(40, (total or 0) // 40 + 10)
    seen, rounds = browser.scroll_until(CARD_CSS, target=total, max_rounds=max_rounds)
    return browser.html, {"items_seen": seen, "actions": rounds, "offer_count": total}


def _int(pattern: str, text: str) -> int | None:
    m = re.search(pattern, text)
    return int(m.group(1).replace(".", "").replace(",", "")) if m else None


def parse(html: str, category: str, slug: str) -> ParseResult:
    soup = BeautifulSoup(html, "lxml")
    records: dict[str, ProductRecord] = {}
    for a in soup.select(CARD_CSS):
        href = a.get("href") or ""
        m = re.search(r"/product/(.+?)(?:-(\d{8,14}))?-p(\d+)/?$", href)
        if not m:
            continue
        product_id = f"p{m.group(3)}"
        if product_id in records:
            continue
        info = a.find_parent(class_="info") or a.parent.parent
        price_el = info.select_one(".field-price")
        sale = None
        if price_el:
            spans = [s for s in price_el.find_all("span") if "lbl-discount" not in (s.get("class") or [])]
            sale = parse_money(spans[-1].get_text()) if spans else parse_money(price_el.get_text())
        old_el = info.select_one(".field-price-old")
        list_price = parse_money(old_el.get_text()) if old_el else None
        disc_el = info.select_one(".lbl-discount")
        rating_el = info.select_one(".lbl-rating")
        text = info.get_text(" | ", strip=True)
        rating = None
        if rating_el:
            try:
                rating = float(rating_el.get_text(strip=True).replace(",", "."))
            except ValueError:
                pass
        records[product_id] = ProductRecord(
            site=SITE,
            category=category,
            product_id=product_id,
            product_name=a.get("title") or a.get_text(" ", strip=True),
            product_url=urljoin(ORIGIN, href),
            price=sale,
            list_price=list_price or sale,
            discount_pct=float(re.sub(r"[^\d.]", "", disc_el.get_text())) if disc_el and re.search(r"\d", disc_el.get_text())
            else discount_pct(sale, list_price),
            rating=rating,
            rating_count=_int(r"Đánh giá:\s*(\d[\d.,]*)", text),
            view_count=_int(r"(\d[\d.,]*)\s*Lượt xem", text),
            store=STORE,
            payload={"barcode": m.group(2), "slug": m.group(1), "card_text": text[:600]},
        )
    return ParseResult(SITE, category, list(records.values()), offer_count=_total(soup.get_text(" ")))

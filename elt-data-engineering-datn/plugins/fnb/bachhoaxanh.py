"""Adapter Bách Hóa Xanh.

Cấu trúc (khảo sát 03/12/2026): Next.js; danh sách sản phẩm không có trong HTML ban đầu, tải qua
api.bachhoaxanh.com/gw/Category/AjaxProduct (host này không có robots.txt). Trang đầu hiện ~16–20
sản phẩm, phần còn lại tải khi bấm "Xem thêm". Không công bố tổng số sản phẩm -> không tính độ phủ.
Danh mục lấy từ sitemap chính thức /sitemapnew/sitemap-cate. robots.txt cấm /sp/*, /sieu-thi-*, *st=...
Giá chưa chọn vị trí giao hàng (giá mặc định của website).

Thẻ sản phẩm: <a href="/<danh-muc>/<slug>"><h3 class="product_name">; trong cùng khối có
.product_price (giá + quy cách "/600g"), giá gốc gạch ngang, "-14%", đơn giá "(49.000đ/kg)",
và với flash sale: "Tối đa 10 sp/đơn", "Còn 94 suất", "Kết thúc sau hh:mm:ss".
"""

import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from fnb.base import Browser, ParseResult, ProductRecord, discount_pct, image_url, parse_money

SITE = "bachhoaxanh"
ORIGIN = "https://www.bachhoaxanh.com"
CARD_CSS = "a h3.product_name"
MORE_XPATH = "//div[contains(@class,'cursor-pointer')][normalize-space(.)='Xem thêm']"
PROMO = re.compile(r"(Tối đa [^|]+|Còn \d[\d.]* [^|]*|Kết thúc sau\s*[\d: ]+|Flash Sale)")


def page_url(slug: str) -> str:
    return f"{ORIGIN}/{slug}"


def crawl(browser: Browser, slug: str) -> tuple[str, dict]:
    browser.open(page_url(slug), CARD_CSS)
    seen, clicks = browser.click_more(CARD_CSS, MORE_XPATH)
    return browser.html, {"items_seen": seen, "actions": clicks}


def _card_of(h3):
    el = h3
    for _ in range(6):
        el = el.parent
        if el is None:
            return None
        if el.select_one(".product_price"):
            return el
    return None


def parse(html: str, category: str, slug: str) -> ParseResult:
    soup = BeautifulSoup(html, "lxml")
    records: dict[str, ProductRecord] = {}
    for h3 in soup.select("a h3.product_name"):
        a = h3.find_parent("a")
        href = a.get("href") if a else None
        if not href:
            continue
        path = urlsplit(urljoin(ORIGIN, href)).path
        if not path.startswith(f"/{slug}/"):      # bỏ sản phẩm gợi ý của danh mục khác
            continue
        product_id = path.rstrip("/").rsplit("/", 1)[-1]
        if product_id in records:
            continue
        card = _card_of(h3)
        if card is None:
            continue
        price_el = card.select_one(".product_price")
        unit_el = price_el.find("div") if price_el else None
        old_el = card.find(class_=lambda c: c and "line-through" in c)
        text = card.get_text(" | ", strip=True)
        price = parse_money(price_el.get_text(" ", strip=True)) if price_el else None
        list_price = parse_money(old_el.get_text(" ", strip=True)) if old_el else None
        m_disc = re.search(r"-?\s*\|?\s*(\d{1,2})\s*%", text)
        m_unit_price = re.search(r"\(([\d.,]+\s*đ\s*/\s*\w+)\)", text)
        outer = card.parent.get_text(" | ", strip=True) if card.parent else text
        promos = list(dict.fromkeys(p.strip(" |") for p in PROMO.findall(outer)))
        records[product_id] = ProductRecord(
            site=SITE,
            category=category,
            product_id=product_id,
            product_name=h3.get_text(" ", strip=True) or card.get("title"),
            product_url=urljoin(ORIGIN, path),
            price=price,
            list_price=list_price,
            discount_pct=float(m_disc.group(1)) if m_disc else discount_pct(price, list_price),
            unit_text=unit_el.get_text(strip=True) if unit_el else None,
            unit_price_text=m_unit_price.group(1).replace(" ", "") if m_unit_price else None,
            promo_text=" | ".join(promos) or None,
            payload={"card_text": text[:600], "promo_text": promos, "image": image_url(card, ORIGIN, max_up=2)},
        )
    return ParseResult(SITE, category, list(records.values()), offer_count=None)

"""Adapter Co.op Online (chuỗi Co.opmart – Saigon Co.op).

Cấu trúc (khảo sát 05/12/2026): Next.js (nền tảng Teko). Trang danh mục /c/<slug> có sẵn 40 sản phẩm đầu
trong HTML; phần còn lại tải khi bấm "Xem thêm sản phẩm" (tham số ?page= không có tác dụng phía máy chủ).
Trang ghi tổng số "(265 sản phẩm)" -> tính được độ phủ. robots.txt chỉ cấm /checkout, /login, /account,
/search... Giá là giá mặc định của website (chưa chọn địa chỉ giao hàng; trang dùng bộ "sgc").

Thẻ: div[data-testid=product-card][data-content-region-name=itemProductResult] (bỏ khối gợi ý / nổi bật),
data-content-name = mã SKU; h3 = tên; .att-product-detail-latest-price = giá bán ("30,500 ₫") kèm đơn vị
"/Vỉ"; .att-product-detail-retail-price = giá gốc; "-15%"; .product-brand-name = thương hiệu.
"""

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from fnb.base import Browser, ParseResult, ProductRecord, discount_pct, image_url, parse_money

SITE = "cooponline"
ORIGIN = "https://cooponline.vn"
CARD_CSS = "div[data-testid='product-card'][data-content-region-name='itemProductResult']"
LINK_CSS = "a[href*='--s']"   # link sản phẩm ".../<ten>--s<mã>": dự phòng khi giao diện đổi (base.Browser.link_css)
MORE_XPATH = "//button[contains(normalize-space(.),'Xem thêm sản phẩm')]"
TOTAL = re.compile(r"\((\d[\d.,]*)\s*sản phẩm\)")


def page_url(slug: str) -> str:
    return f"{ORIGIN}/c/{slug}"


def _total(text: str) -> int | None:
    m = TOTAL.search(text)
    return int(re.sub(r"\D", "", m.group(1))) if m else None


def crawl(browser: Browser, slug: str) -> tuple[str, dict]:
    browser.open(page_url(slug), CARD_CSS)
    total = _total(browser.body_text())
    # mỗi lần bấm thêm 40 sản phẩm
    max_clicks = max(20, (total or 0) // 40 + 5)
    seen, clicks = browser.click_more(CARD_CSS, MORE_XPATH, max_clicks=max_clicks)
    return browser.html, {"items_seen": seen, "actions": clicks, "offer_count": total}


def parse(html: str, category: str, slug: str) -> ParseResult:
    soup = BeautifulSoup(html, "lxml")
    records: dict[str, ProductRecord] = {}
    for card in soup.select(CARD_CSS):
        sku = card.get("data-content-name")
        a = card.select_one("a[href*='--s']")
        h3 = card.select_one("h3")
        if not sku or not a or not h3 or sku in records:
            continue
        price_el = card.select_one(".att-product-detail-latest-price")
        old_el = card.select_one(".att-product-detail-retail-price")
        price = parse_money(price_el.get_text(" ", strip=True)) if price_el else None
        list_price = parse_money(old_el.get_text(" ", strip=True)) if old_el else None
        uom = None
        if price_el and price_el.find_next_sibling("span"):
            uom = price_el.find_next_sibling("span").get_text(strip=True).lstrip("/") or None
        text = card.get_text(" | ", strip=True)
        m_disc = re.search(r"-(\d{1,2})%", text)
        brand = card.select_one(".product-brand-name")
        records[sku] = ProductRecord(
            site=SITE,
            category=category,
            product_id=sku,
            product_name=h3.get("title") or h3.get_text(" ", strip=True),
            product_url=urljoin(ORIGIN, a.get("href")),
            price=price,
            list_price=list_price or price,
            discount_pct=float(m_disc.group(1)) if m_disc else discount_pct(price, list_price),
            unit_text=uom,                         # đơn vị bán: "Vỉ", "Gói", "Kg"...
            promo_text=" | ".join(p for p in ("Tiết kiệm", "Tạm hết hàng") if p in text) or None,
            group_name=brand.get_text(strip=True) if brand else None,   # thương hiệu
            payload={"card_text": text[:600], "brand": brand.get_text(strip=True) if brand else None,
                     "out_of_stock": "Tạm hết hàng" in text,
                     "seller_sku": (a.get("sellersku") or None), "image": image_url(card, ORIGIN)},
        )
    return ParseResult(SITE, category, list(records.values()), offer_count=_total(soup.get_text(" ")))

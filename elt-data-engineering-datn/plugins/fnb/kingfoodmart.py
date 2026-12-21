"""Adapter Kingfoodmart (chuỗi siêu thị cao cấp, nền tảng OneLife).

Cấu trúc (khảo sát 05/12/2026): Next.js. Trang danh mục lớn /<slug> ghi tổng "Có 719 sản phẩm trong ..."
-> tính được độ phủ. Hiện sẵn ~70 thẻ; cuộn xuống tải thêm (infinite scroll) -> cuộn đến đủ tổng số.
robots.txt chỉ cấm /my-orders, /account, /profile, /checkout... Giá mặc định của website (chưa chọn
siêu thị / địa chỉ giao).

Thẻ: div.product-card[data-id] > a[data-product-id][href="/<danh-muc-con>/<slug-san-pham>"]; trong thẻ có
"-24%", giá bán "189.000 đ", giá gốc "249.000 đ", "Tiết kiệm 60K", có khi "Đã bán 527/1.000" (số suất khuyến
mãi đã bán / tổng suất – KHÔNG phải tổng số đã bán), "Đặt trước", "Còn 2 ngày".
Danh mục con nằm trong URL sản phẩm (vd. /thit-heo-tuoi/...) -> lưu ở group_name để dbt xếp nhóm chuẩn.
"""

import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from fnb.base import Browser, ParseResult, ProductRecord, discount_pct, image_url

SITE = "kingfoodmart"
ORIGIN = "https://kingfoodmart.com"
CARD_CSS = "div.product-card"
LINK_CSS = "a[data-product-id][href]"   # dự phòng khi giao diện đổi (base.Browser.link_css)
TOTAL = re.compile(r"Có\s*(\d[\d.,]*)\s*sản phẩm")
VND = re.compile(r"(\d{1,3}(?:[.,]\d{3})+|\d+)\s*đ")


def page_url(slug: str) -> str:
    return f"{ORIGIN}/{slug}"


def _total(text: str) -> int | None:
    m = TOTAL.search(text)
    return int(re.sub(r"\D", "", m.group(1))) if m else None


def crawl(browser: Browser, slug: str) -> tuple[str, dict]:
    """Cuộn tải tiếp (infinite scroll) đến khi đủ tổng số web công bố. Nút "Xem thêm" trên trang chỉ là
    mở rộng đoạn mô tả SEO, không tải sản phẩm -> không bấm."""
    browser.open(page_url(slug), CARD_CSS)
    total = _total(browser.body_text())
    seen, rounds = browser.scroll_until(CARD_CSS, target=total, max_rounds=max(30, (total or 0) // 40 + 10))
    return browser.html, {"items_seen": seen, "actions": rounds, "offer_count": total}


def _money(s: str) -> int | None:
    return int(re.sub(r"\D", "", s)) if s else None


def parse(html: str, category: str, slug: str) -> ParseResult:
    soup = BeautifulSoup(html, "lxml")
    records: dict[str, ProductRecord] = {}
    for card in soup.select(CARD_CSS):
        a = card.select_one("a[data-product-id][href]")
        if not a:
            continue
        pid = a.get("data-product-id") or card.get("data-id")
        if not pid or pid in records:
            continue
        path = urlsplit(urljoin(ORIGIN, a["href"])).path
        sub = path.strip("/").split("/")[0] if path.count("/") >= 2 else None
        text = card.get_text(" | ", strip=True)
        flat = card.get_text(" ", strip=True)
        prices = [_money(m.group(1)) for m in VND.finditer(flat)]
        prices = [p for p in prices if p and p >= 500]
        price = prices[0] if prices else None
        list_price = prices[1] if len(prices) > 1 and prices[1] > (price or 0) else price
        m_disc = re.search(r"-(\d{1,2})%", text)
        name_el = card.select_one("img[alt]")
        name = name_el.get("alt") if name_el else None
        m_quota = re.search(r"Đã bán\s*([\d.]+)\s*/\s*([\d.]+)", text)
        promos = [p for p in ("Đặt trước", "Tiết kiệm") if p in text]
        if m_quota:
            promos.append(m_quota.group(0))
        m_left = re.search(r"Còn\s+[\d: ]+(?:ngày|giờ)?", text)
        if m_left:
            promos.append(m_left.group(0).strip())
        records[pid] = ProductRecord(
            site=SITE,
            category=category,
            product_id=pid,
            product_name=name,
            product_url=urljoin(ORIGIN, path),
            price=price,
            list_price=list_price,
            discount_pct=float(m_disc.group(1)) if m_disc else discount_pct(price, list_price),
            promo_text=" | ".join(promos) or None,
            group_name=sub,                          # danh mục con (từ URL), dbt dùng để xếp nhóm chuẩn
            payload={"card_text": text[:600], "sub_category": sub,
                     "promo_sold": int(m_quota.group(1).replace(".", "")) if m_quota else None,
                     "promo_quota": int(m_quota.group(2).replace(".", "")) if m_quota else None,
                     "image": image_url(card, ORIGIN)},
        )
    return ParseResult(SITE, category, list(records.values()), offer_count=_total(soup.get_text(" ")))

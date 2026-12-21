"""Adapter Lotteria (chuỗi thức ăn nhanh).

Cấu trúc (khảo sát 03/12/2026): SPA, toàn bộ menu nằm ở /menu sau khi chạy JS; `/robots.txt` trả về
trang HTML (không có luật). Menu chia nhóm: section.menu-category-section > h2 (BEST SELLER,
PROMOTION, CHICKEN, BURGER, DRINK...); một món có thể nằm ở nhiều nhóm -> giữ nhóm đầu tiên,
danh sách đủ các nhóm lưu trong payload. Mỗi thẻ: a[href="/product/<mã>"][title], giá bán, giá gốc
gạch ngang, nhãn khẩu phần ("2 NGƯỜI"). Không công bố tổng số món -> không tính độ phủ.
"""

from urllib.parse import urljoin

from bs4 import BeautifulSoup

from fnb.base import MONEY, Browser, ParseResult, ProductRecord, discount_pct, image_url, parse_money

SITE = "lotteria"
ORIGIN = "https://www.lotteria.vn"
CARD_CSS = "div.product-item.menu-product-item a[href^='/product/']"
LINK_CSS = "a[href^='/product/']"   # dự phòng khi giao diện đổi (base.Browser.link_css)


def page_url(slug: str) -> str:
    return f"{ORIGIN}/{slug}"


def crawl(browser: Browser, slug: str) -> tuple[str, dict]:
    browser.open(page_url(slug), CARD_CSS, timeout=60)
    seen, rounds = browser.scroll_until(CARD_CSS)   # ảnh/thẻ tải dần khi cuộn
    return browser.html, {"items_seen": seen, "actions": rounds}


def parse(html: str, category: str, slug: str) -> ParseResult:
    soup = BeautifulSoup(html, "lxml")
    records: dict[str, ProductRecord] = {}
    for section in soup.select("section.menu-category-section"):
        heading = section.select_one("h2")
        group = heading.get_text(" ", strip=True) if heading else None
        for card in section.select("div.product-item.menu-product-item"):
            a = card.select_one("a[href^='/product/']")
            if not a:
                continue
            product_id = a["href"].rstrip("/").rsplit("/", 1)[-1]
            if product_id in records:
                records[product_id].payload["groups"].append(group)
                continue
            for svg in card.find_all("svg"):
                svg.decompose()
            name = a.get("title") or ""
            strings = list(card.stripped_strings)
            old_el = card.find(class_=lambda c: c and "line-through" in c)
            list_price = parse_money(old_el.get_text()) if old_el else None
            prices = [parse_money(s) for s in strings if MONEY.search(s)]
            price = next((p for p in prices if p != list_price), prices[0] if prices else None)
            tags = [s for s in strings if s != name and not MONEY.search(s)]
            records[product_id] = ProductRecord(
                site=SITE,
                category=category,
                product_id=product_id,
                product_name=name or (tags[0] if tags else None),
                product_url=urljoin(ORIGIN, a["href"]),
                price=price,
                list_price=list_price or price,
                discount_pct=discount_pct(price, list_price),
                unit_text=" | ".join(tags) or None,   # vd. "2 NGƯỜI"
                group_name=group,
                payload={"groups": [group], "texts": strings, "image": image_url(card, ORIGIN)},
            )
    return ParseResult(SITE, category, list(records.values()), offer_count=None)

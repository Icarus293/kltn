"""Adapter Domino's Pizza Việt Nam (chuỗi F&B).

Cấu trúc (khảo sát 05/12/2026): Next.js. Mỗi nhóm món một trang /product-listing/<Nhóm> (Pizza, Chicken,
Pasta, Appetizer, Dessert, Drinks); danh sách món nằm sẵn trong HTML máy chủ trả về (__NEXT_DATA__ ->
pageProps.products): product_id, product_name, price1 / price2, size (pizza: giá cỡ MEDIUM), tags (Bò, Gà,
Hải sản, Ăn chay...), collections (PREMIUM, SẢN PHẨM MỚI...).
robots.txt cấm /_next/static/ (file JavaScript) -> Chrome chặn các file này theo luật robots, trang không
chạy JS nhưng HTML máy chủ đã đủ dữ liệu. Giá menu online toàn quốc, chưa chọn cửa hàng.
"""

import json
import re

from fnb.base import Browser, ParseResult, ProductRecord, discount_pct

SITE = "dominos"
ORIGIN = "https://dominos.vn"
NEXT_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)


def page_url(slug: str) -> str:
    return f"{ORIGIN}/product-listing/{slug}"


def crawl(browser: Browser, slug: str) -> tuple[str, dict]:
    browser.open(page_url(slug), "script#__NEXT_DATA__")
    products = _products(browser.html)
    return browser.html, {"items_seen": len(products), "actions": 0}


def _products(html: str) -> list[dict]:
    m = NEXT_DATA.search(html)
    if not m:
        return []
    return json.loads(m.group(1)).get("props", {}).get("pageProps", {}).get("products") or []


def parse(html: str, category: str, slug: str) -> ParseResult:
    records: dict[str, ProductRecord] = {}
    for p in _products(html):
        pid = str(p.get("product_id") or "")
        if not pid or pid in records:
            continue
        prices = [x for x in (p.get("price1"), p.get("price2")) if x]
        price = min(prices) if prices else None
        list_price = max(prices) if prices else None
        name = (p.get("product_name") or "").strip()
        records[pid] = ProductRecord(
            site=SITE,
            category=category,
            product_id=pid,
            product_name=name,
            product_url=f"{ORIGIN}/product-listing/{slug}",
            price=price,
            list_price=list_price,
            discount_pct=discount_pct(price, list_price),
            unit_text=p.get("size"),                                     # cỡ áp giá (pizza: MEDIUM)
            group_name=p.get("product_category_code") or slug,           # nhóm món
            payload={
                "product_code": p.get("product_code"),
                "name_en": p.get("product_name_en"),
                "description": p.get("description"),
                "tags": [t.get("name") for t in p.get("tags") or []],
                "collections": [c.get("name") for c in p.get("collections") or []],
                "groups": [p.get("product_category_code") or slug]
                          + [c.get("name") for c in p.get("collections") or []],
                "price1": p.get("price1"), "price2": p.get("price2"),
                "image": p.get("thumbnail_mobile") or p.get("thumbnail") or p.get("pic_url"),
            },
        )
    return ParseResult(SITE, category, list(records.values()), offer_count=None)

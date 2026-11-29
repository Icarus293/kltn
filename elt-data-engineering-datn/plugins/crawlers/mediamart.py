"""Adapter MediaMart.

Cấu trúc trang (khảo sát 11/2026): HTML render phía server. Mỗi sản phẩm là thẻ
`a.product-item[data-id]` (tên `.product-name` / alt ảnh, giá bán `.product-price`,
giá gốc `.product-price-regular span`, % giảm `.product-price-saving`). Hãng lấy từ JSON-LD
ItemList (Product.brand.name, khớp theo sku = data-id).

Phân trang bằng `?page=N` (robots.txt thoáng); dừng khi một trang không còn sản phẩm mới.
Website không công bố tổng số sản phẩm của danh mục nên không tính được độ phủ.
"""

from collections import Counter

from bs4 import BeautifulSoup

from crawlers.base import BaseCrawler, CategoryResult, ProductRecord, parse_money
from crawlers.parsing import extract_ld_json

MAX_PAGES = 40


def _first_segment(href: str) -> str:
    return href.split("?")[0].strip("/").split("/")[0]


class MediaMartCrawler(BaseCrawler):
    site = "mediamart"
    base_url = "https://mediamart.vn"

    @staticmethod
    def _brands(ld: list[dict]) -> dict[str, str]:
        out = {}
        for doc in ld:
            if doc.get("@type") != "ItemList":
                continue
            for el in doc.get("itemListElement", []):
                item = el.get("item") or {}
                brand = (item.get("brand") or {}).get("name") if isinstance(item.get("brand"), dict) else None
                if item.get("sku") and brand:
                    out[str(item["sku"])] = brand
        return out

    def _parse_cards(self, html: str) -> list[dict]:
        soup = BeautifulSoup(html, "lxml")
        cards = []
        for a in soup.select("a.product-item[data-id][href]"):
            img = a.select_one("img[alt]")
            name = a.select_one(".product-name")
            price = a.select_one(".product-price")
            regular = a.select_one(".product-price-regular span")
            saving = a.select_one(".product-price-saving")
            promo = a.select_one(".product-promotionshort")
            cards.append({
                "id": a["data-id"],
                "href": a["href"],
                "name": (img["alt"] if img else None) or (name.get_text(strip=True) if name else None),
                "short_name": name.get_text(strip=True) if name else None,
                "price_text": price.get_text(strip=True) if price else None,
                "regular_price_text": regular.get_text(strip=True) if regular else None,
                "saving": saving.get_text(strip=True) if saving else None,
                "promotion": promo.get_text(strip=True) if promo else None,
            })
        return cards

    def crawl_category(self, category: str, slug: str) -> CategoryResult:
        start_pages = self.pages_fetched
        found: dict[str, ProductRecord] = {}
        brands: dict[str, str] = {}
        valid: set[str] | None = None

        for page in range(1, MAX_PAGES + 1):
            url = f"{self.base_url}/{slug}" + (f"?page={page}" if page > 1 else "")
            html = self.fetch(url)
            brands.update(self._brands(extract_ld_json(html)))
            cards = self._parse_cards(html)
            if valid is None:   # xác định đường dẫn đúng danh mục từ trang đầu
                counts = Counter(_first_segment(c["href"]) for c in cards)
                valid = {s for s, n in counts.items() if n >= 3}
            new = 0
            for c in cards:
                if valid and _first_segment(c["href"]) not in valid:
                    continue
                if c["id"] in found:
                    continue
                price = parse_money(c["price_text"])
                list_price = parse_money(c["regular_price_text"]) or price
                discount = None
                if price and list_price and list_price > price:
                    discount = round(100 * (list_price - price) / list_price, 1)
                found[c["id"]] = ProductRecord(
                    site=self.site,
                    category=category,
                    product_id=str(c["id"]),
                    product_name=c["name"],
                    brand=None,
                    product_url=c["href"] if c["href"].startswith("http") else f"{self.base_url}{c['href']}",
                    price=price,
                    list_price=list_price,
                    discount_pct=discount,
                    source_url=url,
                    payload=c,
                )
                new += 1
            if new == 0:
                break

        for pid, rec in found.items():
            rec.brand = brands.get(pid)
        return CategoryResult(
            site=self.site,
            category=category,
            records=list(found.values()),
            pages_fetched=self.pages_fetched - start_pages,
            offer_count=None,
        )

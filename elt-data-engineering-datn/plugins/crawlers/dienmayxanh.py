"""Adapter Điện Máy Xanh.

Cấu trúc trang (khảo sát 11/2026): Next.js App Router, dữ liệu sản phẩm nằm trong các
khối `self.__next_f.push([1, "..."])` nhúng sẵn trong HTML. Mỗi sản phẩm là một object có
`productCode`, `productPrices` (danh sách chương trình giá), `rate`, `totalRate`, `totalSold`...

Trang danh mục chỉ hiển thị khoảng 30–40 sản phẩm; nút "Xem thêm" gọi `/aj/` (robots.txt cấm),
nên adapter duyệt thêm trang con của từng hãng (lấy từ JSON-LD OfferCatalog) và gộp kết quả.
Giá mặc định theo khu vực Hồ Chí Minh (provinceId 1027) khi không gửi cookie khu vực.
"""

import json
import re
from collections import Counter
from typing import Any

from crawlers.base import BaseCrawler, CategoryResult, DisallowedByRobots, ProductRecord, parse_sold

_FLIGHT_RE = re.compile(r'self\.__next_f\.push\(\[1,(".*?")\]\)</script>', re.S)
_LD_RE = re.compile(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', re.S)
_DECODER = json.JSONDecoder()


def extract_flight(html: str) -> str:
    parts = []
    for m in _FLIGHT_RE.finditer(html):
        try:
            parts.append(json.loads(m.group(1)))
        except json.JSONDecodeError:
            continue
    return "".join(parts)


def _enclosing_object(text: str, pos: int, max_tries: int = 80) -> dict | None:
    """Tìm object JSON nhỏ nhất bao quanh vị trí `pos` có cả `productCode` và `productPrices`."""
    i = pos
    for _ in range(max_tries):
        i = text.rfind("{", 0, i)
        if i < 0:
            return None
        try:
            obj, end = _DECODER.raw_decode(text, i)
        except json.JSONDecodeError:
            continue
        if end > pos and isinstance(obj, dict) and "productCode" in obj and "productPrices" in obj:
            return obj
    return None


def extract_products(flight: str) -> dict[str, dict]:
    products: dict[str, dict] = {}
    for m in re.finditer(r'"productCode":"', flight):
        obj = _enclosing_object(flight, m.start())
        if obj and obj.get("productCode"):
            products.setdefault(obj["productCode"], obj)
    return products


def extract_ld_json(html: str) -> list[dict]:
    out = []
    for blob in _LD_RE.findall(html):
        try:
            data = json.loads(blob)
        except json.JSONDecodeError:
            continue
        out.extend(data if isinstance(data, list) else [data])
    return out


class DienMayXanhCrawler(BaseCrawler):
    site = "dienmayxanh"
    base_url = "https://www.dienmayxanh.com"

    def _brand_pages(self, ld: list[dict]) -> list[str]:
        urls = []
        for doc in ld:
            if doc.get("@type") != "OfferCatalog":
                continue
            for item in doc.get("itemListElement", []):
                for prop in item.get("additionalProperty", []):
                    value = prop.get("value", "")
                    if isinstance(value, str) and value.startswith(self.base_url):
                        urls.append(value)
        return list(dict.fromkeys(urls))

    @staticmethod
    def _offer_count(ld: list[dict]) -> int | None:
        for doc in ld:
            offers = doc.get("offers") or {}
            if doc.get("@type") == "CollectionPage" and offers.get("offerCount"):
                return int(offers["offerCount"])
        for doc in ld:
            if doc.get("@type") == "OfferCatalog" and doc.get("numberOfItems"):
                return int(doc["numberOfItems"])
        return None

    def _to_record(self, category: str, obj: dict[str, Any], source_url: str) -> ProductRecord:
        prices = [p for p in (obj.get("productPrices") or []) if p.get("price")]
        buyable = [p for p in prices if p.get("isCanBuy")] or prices
        best = min(buyable, key=lambda p: p["price"]) if buyable else {}
        list_price = max((p.get("sysPrice") or 0 for p in prices), default=0) or None
        price = None if obj.get("hiddenPrice") else best.get("price")
        discount = None
        if price and list_price and list_price > price:
            discount = round(100 * (list_price - price) / list_price, 1)
        sold_text = obj.get("totalSold") or None
        return ProductRecord(
            site=self.site,
            category=category,
            product_id=str(obj["productCode"]),
            product_name=obj.get("productNameSKU") or obj.get("modelName") or obj.get("name"),
            brand=(obj.get("brand") or {}).get("brandName"),
            product_url=f"{self.base_url}/{obj['url']}" if obj.get("url") else None,
            price=price,
            list_price=list_price,
            discount_pct=discount,
            promo_type=str(best.get("saleProgramTypeId")) if best.get("saleProgramTypeId") else None,
            promo_end=best.get("endDate") or None,
            in_stock=any(p.get("isCanBuy") for p in prices) if prices else None,
            rating=obj.get("rate"),
            rating_count=obj.get("totalRate"),
            sold_text=sold_text,
            sold_qty=parse_sold(sold_text),
            source_url=source_url,
            payload=obj,
        )

    def crawl_category(self, category: str, slug: str) -> CategoryResult:
        start_pages = self.pages_fetched
        main_url = f"{self.base_url}/{slug}"
        html = self.fetch(main_url)
        ld = extract_ld_json(html)
        main_products = extract_products(extract_flight(html))

        # Giữ đúng danh mục: mã danh mục xuất hiện >= 3 lần trên trang chính
        # (loại sản phẩm gợi ý/khuyến mãi của ngành hàng khác cũng nhúng trong trang).
        code_counts = Counter(p.get("categoryCode") for p in main_products.values())
        valid_codes = {c for c, n in code_counts.items() if c and n >= 3}

        def keep(obj: dict) -> bool:
            if valid_codes:
                return obj.get("categoryCode") in valid_codes
            return str(obj.get("url", "")).startswith(f"{slug}/")

        found: dict[str, ProductRecord] = {}
        for code, obj in main_products.items():
            if keep(obj):
                found[code] = self._to_record(category, obj, main_url)

        for brand_url in self._brand_pages(ld):
            try:
                brand_html = self.fetch(brand_url)
            except DisallowedByRobots:
                continue
            for code, obj in extract_products(extract_flight(brand_html)).items():
                if code not in found and keep(obj):
                    found[code] = self._to_record(category, obj, brand_url)

        return CategoryResult(
            site=self.site,
            category=category,
            records=list(found.values()),
            pages_fetched=self.pages_fetched - start_pages,
            offer_count=self._offer_count(ld),
        )

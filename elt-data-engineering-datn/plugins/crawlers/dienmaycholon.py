"""Adapter Điện máy Chợ Lớn.

Cấu trúc trang (khảo sát 11/2026): HTML render phía server. Mỗi sản phẩm là thẻ `a.product-card`
(tên ở `.product-title`, giá bán `.product-price-new`, giá cũ + % giảm ở `.product-price-old`,
"4.9 • Đã bán 3.7k" ở `.product-rating`); mã sản phẩm nằm ở nút so sánh `a.item-ss[data-id]`.
Tổng số sản phẩm của danh mục lấy từ JSON-LD (AggregateOffer.offerCount).

Giới hạn: tham số `?page=` không có tác dụng, API tải thêm (`/api/*`) bị robots.txt cấm,
nên adapter duyệt thêm trang con theo hãng (`/<danh-muc>-<hang>`) và gộp kết quả.
"""

import re
from collections import Counter

from bs4 import BeautifulSoup

from crawlers.base import BaseCrawler, CategoryResult, DisallowedByRobots, ProductRecord, parse_money, parse_sold
from crawlers.parsing import extract_ld_json


def _first_segment(href: str) -> str:
    return href.split("?")[0].strip("/").split("/")[0]


class DienMayChoLonCrawler(BaseCrawler):
    site = "dienmaycholon"
    base_url = "https://dienmaycholon.com"

    @staticmethod
    def _offer_count(ld: list[dict]) -> int | None:
        for doc in ld:
            offers = doc.get("offers") or {}
            if offers.get("offerCount"):
                return int(offers["offerCount"])
        return None

    @staticmethod
    def _brand_names(ld: list[dict]) -> dict[str, str]:
        """slug hãng -> tên hãng hiển thị, lấy từ JSON-LD Product.brand.name."""
        names = {}
        for doc in ld:
            brand = doc.get("brand") or {}
            values = brand.get("name") if isinstance(brand, dict) else None
            for name in values if isinstance(values, list) else [values] if values else []:
                names[re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")] = name
        return names

    def _parse_cards(self, html: str) -> list[dict]:
        soup = BeautifulSoup(html, "lxml")
        cards = []
        for a in soup.select("a.product-card[href]"):
            box = a.find_parent("li") or a.parent
            compare = box.select_one("a.item-ss[data-id]") if box else None
            title = a.select_one(".product-title")
            new = a.select_one(".product-price-new")
            old = a.select_one(".product-price-old")
            badge = old.select_one(".product-badge") if old else None
            rating_el = box.select_one(".product-rating") if box else None
            rating_text = re.sub(r"\s+", " ", rating_el.get_text(" ")).strip() if rating_el else ""
            old_text = old.get_text(" ") if old else ""
            if badge:
                old_text = old_text.replace(badge.get_text(), "")
            rating = re.match(r"\s*(\d+(?:[.,]\d+)?)", rating_text)
            sold = re.search(r"Đã bán\s*([\d.,]+\s*(?:k|tr)?)", rating_text, re.I)
            cards.append({
                "id": compare["data-id"] if compare else a["href"],
                "href": a["href"],
                "name": a.get("title") or (title.get_text(strip=True) if title else None),
                "price_text": new.get_text(strip=True) if new else None,
                "old_price_text": old_text.strip() or None,
                "badge": badge.get_text(strip=True) if badge else None,
                "rating_text": rating_text or None,
                "rating": float(rating.group(1).replace(",", ".")) if rating else None,
                "sold_text": f"Đã bán {sold.group(1)}" if sold else None,
            })
        return cards

    def _to_record(self, category: str, card: dict, brand: str | None, source_url: str) -> ProductRecord:
        price = parse_money(card["price_text"])
        list_price = parse_money(card["old_price_text"]) or price
        discount = None
        if price and list_price and list_price > price:
            discount = round(100 * (list_price - price) / list_price, 1)
        href = card["href"]
        return ProductRecord(
            site=self.site,
            category=category,
            product_id=str(card["id"]),
            product_name=card["name"],
            brand=brand,
            product_url=href if href.startswith("http") else f"{self.base_url}{href}",
            price=price,
            list_price=list_price,
            discount_pct=discount,
            rating=card["rating"],
            sold_text=card["sold_text"],
            sold_qty=parse_sold(card["sold_text"]),
            source_url=source_url,
            payload=card,
        )

    def crawl_category(self, category: str, slug: str) -> CategoryResult:
        start_pages = self.pages_fetched
        main_url = f"{self.base_url}/{slug}"
        html = self.fetch(main_url)
        ld = extract_ld_json(html)
        brand_names = self._brand_names(ld)
        main_cards = self._parse_cards(html)

        # Đường dẫn sản phẩm của đúng danh mục: phân đoạn đầu xuất hiện >= 3 lần trên trang chính
        seg_counts = Counter(_first_segment(c["href"]) for c in main_cards)
        valid = {s for s, n in seg_counts.items() if n >= 3}

        def keep(card: dict) -> bool:
            return not valid or _first_segment(card["href"]) in valid

        found: dict[str, ProductRecord] = {}
        for c in main_cards:
            if keep(c):
                found.setdefault(str(c["id"]), self._to_record(category, c, None, main_url))

        brand_slugs = list(dict.fromkeys(re.findall(rf'href="(?:{re.escape(self.base_url)})?/{re.escape(slug)}-([a-z0-9-]+)"', html)))
        for b in brand_slugs:
            url = f"{main_url}-{b}"
            try:
                page = self.fetch(url)
            except DisallowedByRobots:
                continue
            brand = brand_names.get(b) or (b.upper() if len(b) <= 3 else b.replace("-", " ").title())
            for c in self._parse_cards(page):
                if not keep(c):
                    continue
                rec = found.get(str(c["id"]))
                if rec is None:
                    found[str(c["id"])] = self._to_record(category, c, brand, url)
                elif rec.brand is None:
                    rec.brand = brand

        return CategoryResult(
            site=self.site,
            category=category,
            records=list(found.values()),
            pages_fetched=self.pages_fetched - start_pages,
            offer_count=self._offer_count(ld),
        )

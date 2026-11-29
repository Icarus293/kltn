"""Adapter FPT Shop.

Cấu trúc trang (khảo sát 11/2026): Next.js App Router; danh sách sản phẩm là mảng `"items":[...]`
trong khối `self.__next_f`, mỗi phần tử có `code`, `originalPrice`, `currentPrice`,
`discountPercentage`, `endTimeDiscount`, `brand`, `productType`, `averageScore`, `sold`.

Giới hạn: trang danh mục chỉ nhúng sẵn khoảng 24 sản phẩm; tham số `?page=` không có tác dụng,
nút "Xem thêm" gọi API riêng (papi.fptshop.com.vn) và robots.txt cấm các tham số lọc theo hãng.
Vòng này chỉ lấy phần hiển thị sẵn, độ phủ được ghi vào raw._ingestion_log.

`sold.realQuantity` chỉ được tách ra cột sold_qty khi website hiển thị (`isVisible = true`);
số ẩn vẫn nằm trong payload gốc.
"""

import re
from collections import Counter

from crawlers.base import BaseCrawler, CategoryResult, ProductRecord
from crawlers.parsing import extract_flight, json_arrays_after


class FptShopCrawler(BaseCrawler):
    site = "fptshop"
    base_url = "https://fptshop.com.vn"

    @staticmethod
    def _total_count(flight: str) -> int | None:
        m = re.search(r'"totalCount":(\d+)', flight)
        return int(m.group(1)) if m else None

    def _to_record(self, category: str, item: dict, source_url: str) -> ProductRecord:
        price = item.get("currentPrice") or item.get("price")
        list_price = item.get("originalPrice") or item.get("price")
        discount = item.get("discountPercentage")
        if discount is None and price and list_price and list_price > price:
            discount = round(100 * (list_price - price) / list_price, 1)
        sold = item.get("sold") or {}
        sold_qty = sold.get("realQuantity") if sold.get("isVisible") else None
        end = item.get("endTimeDiscount")
        return ProductRecord(
            site=self.site,
            category=category,
            product_id=str(item["code"]),
            product_name=item.get("displayName") or item.get("name"),
            brand=(item.get("brand") or {}).get("name"),
            product_url=f"{self.base_url}/{item['slug']}" if item.get("slug") else None,
            price=price,
            list_price=list_price,
            discount_pct=float(discount) if discount else None,
            promo_type=None,
            promo_end=end[:19] if end else None,     # bỏ hậu tố múi giờ, giữ giờ Việt Nam
            in_stock=None,
            rating=item.get("averageScore") or None,
            rating_count=None,
            sold_text=None,
            sold_qty=sold_qty,
            source_url=source_url,
            payload=item,
        )

    def crawl_category(self, category: str, slug: str) -> CategoryResult:
        start_pages = self.pages_fetched
        url = f"{self.base_url}/{slug}"
        flight = extract_flight(self.fetch(url))

        items: dict[str, dict] = {}
        for arr in json_arrays_after(flight, "items"):
            for it in arr:
                if isinstance(it, dict) and it.get("code") and "currentPrice" in it:
                    items.setdefault(str(it["code"]), it)

        # Trang nào cũng nhúng thêm một khối gợi ý cố định (~40 sản phẩm đủ ngành hàng, vài sản phẩm
        # mỗi loại). Danh sách thật của danh mục có chung tiền tố đường dẫn (vd. "tivi/...",
        # "dien-thoai/..." gồm cả Android lẫn iPhone) -> chỉ giữ tiền tố chiếm đa số.
        def prefix(it: dict) -> str:
            return (it.get("slug") or "").split("/")[0]

        counts = Counter(prefix(it) for it in items.values() if prefix(it))
        main = counts.most_common(1)[0][0] if counts else None
        records = [self._to_record(category, it, url) for it in items.values() if prefix(it) == main]
        return CategoryResult(
            site=self.site,
            category=category,
            records=records,
            pages_fetched=self.pages_fetched - start_pages,
            offer_count=self._total_count(flight),
        )

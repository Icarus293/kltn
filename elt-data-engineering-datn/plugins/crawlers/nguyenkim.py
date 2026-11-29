"""Adapter Nguyễn Kim và Pico (cùng một nền tảng website).

Cấu trúc trang (khảo sát 11/2026): Next.js Pages Router; danh sách sản phẩm của danh mục nằm ở
`__NEXT_DATA__.props.pageProps.pageDetail` = {data: [...], total, pages, page, limit}.
Phân trang bằng `?page=N` (robots.txt không cấm), mỗi trang 25 sản phẩm -> lấy được đủ danh mục.

Trường giá: `price` = giá niêm yết (gạch ngang), `finalPrice` = giá bán hiển thị,
`orderQuantity` = số lượt đặt (số chính xác), `gtin` = mã vạch (dùng để ghép sản phẩm giữa website).
Lần truy cập đầu website trả 302 kèm cookie; requests.Session tự giữ cookie nên không cần xử lý thêm.
"""

from datetime import datetime, timedelta, timezone

from crawlers.base import BaseCrawler, CategoryResult, ProductRecord
from crawlers.parsing import extract_next_data

_VN = timezone(timedelta(hours=7))
MAX_PAGES = 60


def _vi(value) -> str | None:
    if isinstance(value, dict):
        return value.get("vi") or next(iter(value.values()), None)
    return value


class NguyenKimCrawler(BaseCrawler):
    site = "nguyenkim"
    base_url = "https://www.nguyenkim.com"

    def _to_record(self, category: str, item: dict, source_url: str) -> ProductRecord:
        list_price = item.get("price")
        price = item.get("finalPrice") or item.get("salePrice") or list_price
        discount = None
        if price and list_price and list_price > price:
            discount = round(100 * (list_price - price) / list_price, 1)
        slugs = item.get("slugs") or {}
        path = (_vi(slugs.get("value")) or "") + (slugs.get("postfix") or "")
        flash = item.get("flashSale") or {}
        promo_end = None
        if flash.get("endTime"):
            promo_end = datetime.fromtimestamp(flash["endTime"] / 1000, _VN).strftime("%Y-%m-%dT%H:%M:%S")
        return ProductRecord(
            site=self.site,
            category=category,
            product_id=str(item.get("code") or item.get("_id")),
            product_name=_vi(item.get("name")),
            brand=None,                     # website không trả trường hãng; chuẩn hóa ở dbt từ tên sản phẩm
            product_url=f"{self.base_url}/{path}" if path else None,
            price=price,
            list_price=list_price,
            discount_pct=discount,
            promo_type="flash_sale" if flash else None,
            promo_end=promo_end,
            in_stock=(item.get("stockStatus") == "inStock") if item.get("stockStatus") else None,
            rating=None,
            rating_count=None,
            sold_text=None,
            sold_qty=item.get("orderQuantity"),
            source_url=source_url,
            payload=item,
        )

    def crawl_category(self, category: str, slug: str) -> CategoryResult:
        start_pages = self.pages_fetched
        found: dict[str, ProductRecord] = {}
        total = None
        page, pages = 1, 1
        while page <= min(pages, MAX_PAGES):
            url = f"{self.base_url}/{slug}" + (f"?page={page}" if page > 1 else "")
            data = extract_next_data(self.fetch(url)) or {}
            detail = ((data.get("props") or {}).get("pageProps") or {}).get("pageDetail") or {}
            items = detail.get("data") or []
            if not items:
                break
            total = detail.get("total", total)
            pages = detail.get("pages") or pages
            for it in items:
                rec = self._to_record(category, it, url)
                found.setdefault(rec.product_id, rec)
            page += 1
        return CategoryResult(
            site=self.site,
            category=category,
            records=list(found.values()),
            pages_fetched=self.pages_fetched - start_pages,
            offer_count=total,
        )


class PicoCrawler(NguyenKimCrawler):
    site = "pico"
    base_url = "https://pico.vn"

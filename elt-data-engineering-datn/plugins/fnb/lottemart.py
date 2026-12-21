"""Adapter Lotte Mart.

Cấu trúc (khảo sát 03/12/2026): Next.js, sản phẩm tải qua /v1/p/mart/es/<kho>/products/search.
Trang danh mục ghi tổng số ("81 sản phẩm"); cuộn xuống tải tiếp đến đủ -> tính được độ phủ.
URL có mã kho/khu vực `vi-nsg` (giá áp theo kho này). robots.txt rỗng (không cấm đường dẫn nào).

16/12/2026 website đổi giao diện (Tailwind, class dạng "tw:..."): bộ chọn cũ `div.field-name a` không còn ->
cả 17 danh mục báo "không thấy sản phẩm". Cấu trúc mới:
- Mỗi sản phẩm là một <article>, xuất hiện HAI lần: lưới máy tính (div có class "tw:md:grid") và danh sách điện
  thoại ("tw:md:hidden") -> chỉ đếm / tách trong lưới máy tính, và vẫn khử trùng theo mã sản phẩm.
- Thẻ: a[title][href="/vi-nsg/product/<slug>-<mã vạch>-p<id>"] (tên ở title); giá gốc trong <del>, giá bán là
  span class "tw:text-price"; nhãn giảm giá "-55%"; hàng chỉ số gồm 3 cặp icon + số: star-red.svg (điểm đánh giá),
  tw-icon-messages.svg (số đánh giá), tw-icon-eye.svg (lượt xem) – sản phẩm chưa có đánh giá chỉ có lượt xem.
- Mỗi lần cuộn tải thêm 15 sản phẩm (trước đây ~50).
"""

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from fnb.base import Browser, ParseResult, ProductRecord, discount_pct, image_url, parse_money

SITE = "lottemart"
ORIGIN = "https://www.lottemart.vn"
STORE = "vi-nsg"
# [class~=...] so khớp nguyên một class, không cần thoát dấu ":" của Tailwind
GRID_CSS = 'div[class~="tw:md:grid"] article'
CARD_CSS = GRID_CSS + ' a[title][href*="/product/"]'
LINK_CSS = 'a[href*="/product/"]'   # dự phòng khi giao diện đổi (base.Browser.link_css)
PER_SCROLL = 15
# đo 16/12: sau mỗi lần cuộn, 15 sản phẩm mới hiện sau ~1,5 giây -> nghỉ 1,5 giây thay vì ACTION_PAUSE 2,5
# (mỗi lần cuộn chỉ là 1 yêu cầu tải thêm 15 sản phẩm; cùng nhịp với GO! MORE_PAUSE). Chưa đủ thì scroll_until
# tự chờ thêm (cuộn ngược rồi xuống lại, tối đa 8 lần) nên không thiếu sản phẩm.
SCROLL_PAUSE = 1.5
# giao diện mới nặng (mỗi sản phẩm 2 bản + ảnh): 16/12 Đông lạnh 795 sp mất 697 giây, Gia vị lỗi "script timeout"
# -> không tải ảnh (giá không nằm trong ảnh), như Siêu thị GO!
BLOCK_IMAGES = True
# chỉ vẽ thẻ đang trong màn hình (như GO!): thử 16/12, Gia vị 972 sp trước lỗi "script timeout" sau 10 phút,
# có dòng này thì đủ 972/972 trong 375 giây
LIGHT_RENDER_JS = r"""const s=document.createElement('style');
s.textContent='article{content-visibility:auto;contain-intrinsic-size:auto 420px}';
document.head.appendChild(s);"""
TOTAL = re.compile(r"(\d[\d.]*)\s*sản phẩm")
HREF = re.compile(r"/product/(.+?)(?:-(\d{8,14}))?-p(\d+)/?$")


def page_url(slug: str) -> str:
    return f"{ORIGIN}/{STORE}/category/{slug}"


def _total(text: str) -> int | None:
    m = TOTAL.search(text)
    return int(m.group(1).replace(".", "")) if m else None


def crawl(browser: Browser, slug: str) -> tuple[str, dict]:
    browser.open(page_url(slug), CARD_CSS)
    browser.driver.execute_script(LIGHT_RENDER_JS)
    total = _total(browser.body_text())
    # mỗi lần cuộn tải thêm 15 sản phẩm; nhóm lớn (bánh kẹo ~1.900) cần ~130 lần
    # +40: lượt cuối có thể chưa đủ 15 (16/12 Bánh kẹo chạm trần 151 lần, dừng ở 2.051/2.053)
    max_rounds = max(40, (total or 0) // PER_SCROLL + 40)
    seen, rounds = browser.scroll_until(CARD_CSS, target=total, max_rounds=max_rounds, pause=SCROLL_PAUSE)
    return browser.html, {"items_seen": seen, "actions": rounds, "offer_count": total}


def _num(text: str) -> float | None:
    m = re.search(r"\d[\d.,]*", text or "")
    if not m:
        return None
    s = m.group(0)
    # "5.0" là điểm; "1.234" là số nghìn
    if re.fullmatch(r"\d+[.,]\d", s):
        return float(s.replace(",", "."))
    return float(s.replace(".", "").replace(",", ""))


def _metric(card, icon: str) -> float | None:
    img = card.find("img", src=re.compile(icon))
    span = img.find_next_sibling("span") if img else None
    return _num(span.get_text()) if span else None


def parse(html: str, category: str, slug: str) -> ParseResult:
    soup = BeautifulSoup(html, "lxml")
    records: dict[str, ProductRecord] = {}
    for card in soup.select(GRID_CSS):
        a = card.select_one('a[title][href*="/product/"]')
        m = HREF.search(a.get("href") or "") if a else None
        if not m:
            continue
        product_id = f"p{m.group(3)}"
        if product_id in records:
            continue
        price_el = card.select_one('[class~="tw:text-price"]')
        sale = parse_money(price_el.get_text()) if price_el else None
        old_el = card.find("del")
        list_price = parse_money(old_el.get_text()) if old_el else None
        disc = card.find(string=re.compile(r"^\s*-\d+(?:[.,]\d+)?%\s*$"))
        rating, n_rating, views = (_metric(card, k) for k in ("star-red", "tw-icon-messages", "tw-icon-eye"))
        text = card.get_text(" | ", strip=True)
        records[product_id] = ProductRecord(
            site=SITE,
            category=category,
            product_id=product_id,
            product_name=a.get("title") or a.get_text(" ", strip=True),
            product_url=urljoin(ORIGIN, a["href"]),
            price=sale,
            list_price=list_price or sale,
            discount_pct=float(re.sub(r"[^\d.]", "", disc.replace(",", "."))) if disc else discount_pct(sale, list_price),
            rating=rating,
            rating_count=int(n_rating) if n_rating is not None else None,
            view_count=int(views) if views is not None else None,
            store=STORE,
            payload={"barcode": m.group(2), "slug": m.group(1), "card_text": text[:600],
                     "image": image_url(card, ORIGIN)},
        )
    return ParseResult(SITE, category, list(records.values()), offer_count=_total(soup.get_text(" ")))

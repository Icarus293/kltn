"""Adapter Siêu thị GO! (Big C cũ – Central Retail).

Cấu trúc (khảo sát 05/12/2026): Next.js. Trang danh mục /categories/<slug>-i.<id> (danh sách từ sitemap
chính thức /sitemap/categories.xml). robots.txt: "Allow: /" (không cấm gì).
Giá áp theo SIÊU THỊ ĐÃ CHỌN: lần đầu vào trang hiện hộp "Chọn Siêu Thị Của Bạn" với GO! An Lạc (TP.HCM)
chọn sẵn -> bấm xác nhận (nguyên tắc 05/12: được chọn 1 cửa hàng cố định công khai, không đăng nhập).
Lưới sản phẩm: thẻ .stick_camp_prod_item, nội dung "-8.3% | Thịt heo xay GO! VietGAP 500g - 11829 |
56,200đ | 61,300đ" (giá bán, giá gốc); ảnh .../sale-products/<mã hàng>-1.png -> mã sản phẩm.
Khối <section aria-label="Sản phẩm thuộc ..."> là phần SEO (15–18 sản phẩm mẫu) -> bỏ qua.
"""

import re
import time

from bs4 import BeautifulSoup

from fnb.base import ACTION_PAUSE, Browser, ParseResult, ProductRecord, discount_pct

SITE = "sieuthigo"
ORIGIN = "https://sieuthi-go.vn"
STORE = "GO! An Lạc"
# Danh mục lớn (500–900 sản phẩm) phải bấm "Xem thêm" 60–120 lần (~14 sản phẩm/lần, API có chữ ký bảo mật nên
# không gọi trực tiếp); trang càng dài càng nặng vì mỗi thẻ một ảnh -> không tải ảnh (giá không nằm trong ảnh).
BLOCK_IMAGES = True
CARD_CSS = ".stick_camp_prod_item"
MORE_XPATH = "//button[contains(normalize-space(.),'Xem thêm sản phẩm')]"
CONFIRM_STORE_JS = r"""
const b = [...document.querySelectorAll('button')].filter(
  b => b.offsetParent && (b.innerText || '').toUpperCase().includes('CHỌN SIÊU THỊ CỦA BẠN')).pop();
if (b) { b.click(); return true } return false;"""
# Trang dài hơn 1.000 thẻ: mỗi lần "Xem thêm" Chrome dựng lại cả danh sách -> lần bấm thứ 126–150 mất ~40 giây.
# content-visibility:auto = Chrome bỏ qua việc vẽ thẻ nằm ngoài màn hình (HTML / dữ liệu không đổi).
# Đo 09/12, 80 lần bấm Bánh kẹo: 642 giây -> 425 giây, lần bấm 61–80 trung bình 8 giây (trước đó 10–20 giây).
# (Khảo sát 09/12: bộ lọc danh mục con của GO! không có URL riêng, không áp dụng được khi tự động -> không chia nhỏ được.)
LIGHT_RENDER_JS = r"""const s=document.createElement('style');
s.textContent='.stick_camp_prod_item{content-visibility:auto;contain-intrinsic-size:auto 320px}';
document.head.appendChild(s);"""
PRICE = re.compile(r"(\d{1,3}(?:[.,]\d{3})+|\d+)\s*đ")
MORE_PAUSE = 1.5     # giây nghỉ sau mỗi lần bấm "Xem thêm" (chỉ là 1 request API, không tải lại trang)
STALE_WAIT = 3.0     # chưa thấy sản phẩm mới -> chờ thêm (máy chủ GO! trả các trang sau chậm dần)
STALE_LIMIT = 5      # 5 lần bấm liền không thêm sản phẩm -> coi là hết (06/12: dừng sau 3 lần thì thiếu
                     # nhiều – Đồ uống 108/748 – khi máy chủ chậm)
MAX_CLICKS = 150     # trần số lần bấm; chạm trần -> capped=True trong meta (Bánh kẹo 07/12, 09/12 chạm đúng 150)


def page_url(slug: str) -> str:
    return f"{ORIGIN}/categories/{slug}"


def crawl(browser: Browser, slug: str) -> tuple[str, dict]:
    # Mở trang rồi chờ lưới sản phẩm; trong lúc chờ, nếu hộp "Chọn Siêu Thị" hiện (lần vào đầu) thì xác nhận.
    # (Chờ cứng thẻ sản phẩm sẽ mất trọn thời hạn chờ khi hộp thoại che lưới.)
    browser.open(page_url(slug), "body")
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline and not browser.count(CARD_CSS):
        if browser.driver.execute_script(CONFIRM_STORE_JS):
            time.sleep(ACTION_PAUSE)
        time.sleep(1)
    if not browser.count(CARD_CSS):
        raise TimeoutError(f"không thấy sản phẩm ({CARD_CSS}) trên {page_url(slug)}")
    browser.driver.execute_script(LIGHT_RENDER_JS)
    stats = _load_all(browser)
    return browser.html, {**stats, "store": STORE}


def _load_all(browser: Browser, max_clicks: int = MAX_CLICKS) -> dict:
    """Bấm "Xem thêm sản phẩm" đến hết, nghỉ MORE_PAUSE giây sau mỗi lần bấm.

    Nút có thể bị coi là "ẩn" (sau lần bấm đầu, hoặc khi không tải ảnh) nhưng vẫn bấm được bằng JS -> có nút là
    bấm; dừng khi hết nút hoặc STALE_LIMIT lần bấm liền không thêm sản phẩm (mỗi lần như vậy chờ thêm STALE_WAIT).
    Đo 05–06/12 (danh mục Sữa, ~860 sản phẩm): cuộn + bấm + nghỉ 2 lần 2,5 giây, có tải ảnh: 25 phút; cách này
    + không tải ảnh: 11 phút. Chờ "đến khi số thẻ tăng" chậm hơn (18 phút) vì API của GO! trả trang sau chậm dần;
    gọi thẳng API thì không được (API yêu cầu chữ ký bảo mật do trang tạo – không né cơ chế này).

    Trả về items_seen, actions, click_secs (thời gian mỗi lần bấm, để biết chậm do máy chủ hay trình duyệt)
    và capped=True nếu dừng vì chạm trần max_clicks (dữ liệu có thể chưa đủ)."""
    from selenium.webdriver.common.by import By

    last, clicks, stale = browser.count(CARD_CSS), 0, 0
    click_secs: list[float] = []
    while clicks < max_clicks:
        t0 = time.monotonic()
        buttons = browser.driver.find_elements(By.XPATH, MORE_XPATH)
        if not buttons:
            browser.driver.execute_script("window.scrollTo(0, document.body.scrollHeight)")
            time.sleep(MORE_PAUSE)
            buttons = browser.driver.find_elements(By.XPATH, MORE_XPATH)
            if not buttons:
                break
        browser.driver.execute_script("arguments[0].scrollIntoView({block:'center'}); arguments[0].click();",
                                      buttons[0])
        clicks += 1
        time.sleep(MORE_PAUSE)
        now = browser.count(CARD_CSS)
        if now <= last:                     # máy chủ trả chậm: chờ thêm rồi đếm lại trước khi coi là "hết"
            time.sleep(STALE_WAIT)
            now = browser.count(CARD_CSS)
        stale = stale + 1 if now <= last else 0
        last = max(last, now)
        click_secs.append(round(time.monotonic() - t0, 1))
        if stale >= STALE_LIMIT:
            break
    return {"items_seen": last, "actions": clicks, "capped": clicks >= max_clicks, "click_secs": click_secs}


def parse(html: str, category: str, slug: str) -> ParseResult:
    soup = BeautifulSoup(html, "lxml")
    records: dict[str, ProductRecord] = {}
    for card in soup.select(CARD_CSS):
        if card.find_parent("section", attrs={"aria-label": True}):
            continue
        parts = [p.strip() for p in card.get_text("\n").split("\n") if p.strip()]
        # giá hiển thị tách nhiều thẻ con ("56" + "," + "200đ") -> lấy thẻ NGOÀI CÙNG mà toàn bộ chữ là
        # một mức giá (thẻ cha của nó thì chứa thêm chữ khác)
        prices = []
        for tag in card.find_all(True):
            m = PRICE.fullmatch(tag.get_text("", strip=True))
            if m and not (tag.parent and PRICE.fullmatch(tag.parent.get_text("", strip=True))):
                prices.append(int(re.sub(r"\D", "", m.group(1))))
        names = [p for p in parts if not re.search(r"\dđ$|^[.,]?\d+$|^[.,]\d", p)
                 and not re.fullmatch(r"-?[\d.,]+\s*%", p) and len(p) > 3]
        if not names or not prices:
            continue
        raw_name = names[0]
        m_code = re.search(r"\s+-\s+(\d{3,})\s*$", raw_name)
        name = raw_name[: m_code.start()] if m_code else raw_name
        img = next((i.get("src") for i in card.find_all("img") if "product" in (i.get("src") or "")), None)
        m_img = re.search(r"/(?:sale-)?products/(\w+?)-\d+\.\w+", img or "")
        pid = (m_img.group(1) if m_img else None) or (m_code.group(1) if m_code else None)
        if not pid or pid in records:
            continue
        price = prices[0]
        list_price = prices[1] if len(prices) > 1 and prices[1] > price else price
        m_disc = next((re.search(r"([\d.,]+)\s*%", p) for p in parts if re.fullmatch(r"-?[\d.,]+\s*%", p)), None)
        records[pid] = ProductRecord(
            site=SITE,
            category=category,
            product_id=pid,
            product_name=name.strip(),
            product_url=page_url(slug),
            price=price,
            list_price=list_price,
            discount_pct=float(m_disc.group(1).replace(",", ".")) if m_disc else discount_pct(price, list_price),
            store=STORE,
            payload={"card_text": " | ".join(parts)[:600], "item_code": m_code.group(1) if m_code else None,
                     "image": img},
        )
    return ParseResult(SITE, category, list(records.values()), offer_count=None)

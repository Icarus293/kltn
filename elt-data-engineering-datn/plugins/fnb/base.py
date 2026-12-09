"""Phần dùng chung: khuôn dữ liệu, robots.txt, trình duyệt Selenium điều khiển từ xa."""

import os
import re
import time
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import requests

SELENIUM_URL = os.getenv("SELENIUM_URL", "http://selenium:4444")
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
PAGE_DELAY = 3.0     # giây nghỉ giữa hai lần mở trang
ACTION_PAUSE = 2.5   # giây chờ sau mỗi lần cuộn / bấm "Xem thêm"
# có phân cách hàng nghìn ("30,500 ₫", "49.000đ") hoặc số nhỏ không phân cách ("700 ₫")
MONEY = re.compile(r"(\d{1,3}(?:[.,]\d{3})+|\d+)\s*(?:₫|đ|VND|VNĐ)", re.I)


class DisallowedByRobots(Exception):
    """robots.txt của website CẤM đường dẫn này -> không thu thập (và không thử lại trong ngày)."""


class RobotsUnavailable(Exception):
    """KHÔNG TẢI ĐƯỢC robots.txt (mất mạng, website lỗi 5xx / quá tải 429). Theo RFC 9309 coi như cấm -> không thu
    thập lần này; nhưng đây là lỗi tạm thời nên KHÔNG tính vào giới hạn bỏ qua trong ngày, lượt sau tự thử lại."""


class NetworkUnavailable(Exception):
    """Trình duyệt mất mạng giữa chừng (không phân giải được tên miền, mất kết nối...). Lỗi tạm thời: thử lại
    ngay vài lần; vẫn lỗi thì ghi bỏ qua nhưng KHÔNG tính vào giới hạn trong ngày, lượt sau tự thu thập bù."""


# Lỗi tạm thời: không tính vào giới hạn bỏ qua trong ngày, không coi là "website đổi cấu trúc"
TEMPORARY_ERRORS = ("RobotsUnavailable", "NetworkUnavailable")
# Mã lỗi mạng của Chrome (net::ERR_...) cho thấy máy mất mạng, không phải website hỏng
NETWORK_ERROR_CODES = ("ERR_NAME_NOT_RESOLVED", "ERR_INTERNET_DISCONNECTED", "ERR_NETWORK_CHANGED",
                       "ERR_NETWORK_IO_SUSPENDED", "ERR_ADDRESS_UNREACHABLE", "ERR_CONNECTION_RESET",
                       "ERR_CONNECTION_REFUSED", "ERR_CONNECTION_TIMED_OUT", "ERR_PROXY_CONNECTION_FAILED")


def is_network_error(exc: BaseException) -> bool:
    return isinstance(exc, (NetworkUnavailable, RobotsUnavailable)) or any(c in str(exc) for c in NETWORK_ERROR_CODES)


def is_temporary_error(error: str | None) -> bool:
    return any(t in (error or "") for t in TEMPORARY_ERRORS)


# Cào "thiếu": trang vẫn tải được nhưng dừng sớm (mạng chậm / máy chủ trả trang sau chậm), vd. 09/12 Co.op
# Thực phẩm đông lạnh 320/607, Kingfoodmart Rau củ quả 393/~690. Nhận biết bằng lịch sử của chính danh mục đó.
PARTIAL_RATIO = 0.8        # < 80% trung vị 7 ngày trước -> coi là thiếu, lượt sau cào lại
PARTIAL_MIN_MEDIAN = 30    # danh mục nhỏ dao động tự nhiên nhiều -> không xét
PARTIAL_MIN_DAYS = 2       # cần ít nhất 2 ngày lịch sử


def is_partial(n: int, median: float | None, days: int) -> bool:
    return bool(median and days >= PARTIAL_MIN_DAYS and median >= PARTIAL_MIN_MEDIAN
                and n < PARTIAL_RATIO * median)


# --------------------------------------------------------------------------- dữ liệu
@dataclass
class ProductRecord:
    site: str
    category: str
    product_id: str
    product_name: str | None
    product_url: str | None
    price: int | None
    list_price: int | None = None
    discount_pct: float | None = None
    unit_text: str | None = None          # quy cách: "/600g", "500G", "2 NGƯỜI"...
    unit_price_text: str | None = None    # đơn giá web hiển thị: "49.000đ/kg"
    promo_text: str | None = None         # flash sale, giới hạn mua, số suất còn lại...
    rating: float | None = None
    rating_count: int | None = None
    view_count: int | None = None
    sold_qty: int | None = None
    group_name: str | None = None         # nhóm con trên trang (vd. nhóm món của Lotteria)
    store: str | None = None              # kho / khu vực áp giá (vd. vi-nsg của Lotte)
    payload: dict = field(default_factory=dict)


@dataclass
class ParseResult:
    site: str
    category: str
    records: list[ProductRecord]
    offer_count: int | None = None        # tổng số sản phẩm website công bố (nếu có)

    @property
    def coverage_pct(self) -> float | None:
        if not self.offer_count:
            return None
        return round(min(100.0, 100.0 * len(self.records) / self.offer_count), 1)


def parse_money(text: str | None) -> int | None:
    if not text:
        return None
    m = MONEY.search(text)
    return int(re.sub(r"\D", "", m.group(1))) if m else None


def discount_pct(price: int | None, list_price: int | None) -> float | None:
    if price and list_price and list_price > price:
        return round(100 * (list_price - price) / list_price, 1)
    return None


# --------------------------------------------------------------------------- robots.txt
class RobotsRules:
    """Luật robots.txt cho User-agent '*', so khớp theo RFC 9309 / Google:
    hỗ trợ '*' và neo cuối '$', luật dài nhất thắng, Allow thắng khi dài bằng nhau."""

    def __init__(self, text: str | None, allow_all: bool = False, disallow_all: bool = False,
                 unavailable: bool = False):
        self.allow_all, self.disallow_all = allow_all, disallow_all
        # unavailable: cấm vì KHÔNG TẢI ĐƯỢC robots.txt (lỗi tạm thời), khác với website cấm thật
        self.unavailable = unavailable
        self.rules: list[tuple[bool, str, re.Pattern]] = []
        if text:
            self._parse(text)

    def _parse(self, text: str) -> None:
        groups: list[tuple[set[str], list[tuple[bool, str]]]] = []
        agents: set[str] = set()
        rules: list[tuple[bool, str]] = []
        last_was_agent = False
        for raw in text.splitlines():
            line = raw.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            key, value = (p.strip() for p in line.split(":", 1))
            key = key.lower()
            if key == "user-agent":
                if not last_was_agent and (agents or rules):
                    groups.append((agents, rules))
                    agents, rules = set(), []
                agents.add(value.lower())
                last_was_agent = True
            elif key in ("allow", "disallow"):
                last_was_agent = False
                if value:
                    rules.append((key == "allow", value))
            else:
                last_was_agent = False
        if agents or rules:
            groups.append((agents, rules))
        for agents, group_rules in groups:
            if "*" in agents:
                for allow, path in group_rules:
                    pattern = re.escape(path).replace(r"\*", ".*")
                    if pattern.endswith(r"\$"):
                        pattern = pattern[:-2] + "$"
                    self.rules.append((allow, path, re.compile(pattern)))

    def allowed(self, url: str) -> bool:
        if self.disallow_all:
            return False
        if self.allow_all:
            return True
        p = urlsplit(url)
        target = (p.path or "/") + (f"?{p.query}" if p.query else "")
        best: tuple[int, bool] | None = None
        for allow, path, pattern in self.rules:
            if pattern.match(target):
                candidate = (len(path), allow)
                if best is None or candidate > best:
                    best = candidate
        return True if best is None else best[1]

    def block_patterns(self, host: str) -> list[str]:
        """Đổi các dòng Disallow thành mẫu URL để Chrome chặn request ngầm (CDP Network.setBlockedURLs).
        Chỉ áp cho đúng host của website; không tính Allow nên có thể chặn dư (an toàn hơn chặn thiếu)."""
        if self.disallow_all:
            return [f"*://{host}/*"]
        out = []
        for allow, path, _ in self.rules:
            if allow:
                continue
            exact = path.endswith("$")
            p = path[:-1] if exact else path
            p = p if p.startswith("/") else "/" + p
            out.append(f"*://{host}{p}" + ("" if exact or p.endswith("*") else "*"))
        return out


ROBOTS_RETRY_DELAYS = (10, 30)   # giây chờ trước lần thử lại thứ 2, thứ 3 (mạng chập chờn khi máy vừa bật)


def load_robots(origin: str, retry_delays: tuple[int, ...] = ROBOTS_RETRY_DELAYS) -> RobotsRules:
    """Tải robots.txt. Lỗi mạng / 5xx / 429 là lỗi tạm thời -> thử lại; vẫn không được thì trả về luật "cấm hết"
    có đánh dấu unavailable=True (RFC 9309: không đọc được robots.txt thì coi như cấm)."""
    r = None
    for delay in (0, *retry_delays):
        if delay:
            time.sleep(delay)
        try:
            r = requests.get(f"{origin}/robots.txt", headers={"User-Agent": USER_AGENT}, timeout=30)
        except requests.RequestException:
            r = None
            continue
        if r.status_code < 500 and r.status_code != 429:
            break
    if r is None or r.status_code >= 500 or r.status_code == 429:
        return RobotsRules(None, disallow_all=True, unavailable=True)
    body = r.text.lstrip()[:200].lower()
    if r.status_code == 200 and not body.startswith(("<!doctype", "<html")):
        return RobotsRules(r.text)
    # 200 nhưng là trang HTML (web SPA trả trang chủ thay cho robots.txt) hoặc 4xx: không có luật
    if r.status_code == 200 or (400 <= r.status_code < 500 and r.status_code not in (401, 403)):
        return RobotsRules(None, allow_all=True)
    return RobotsRules(None, disallow_all=True)  # 401/403: website chặn truy cập tự động -> không cào


# --------------------------------------------------------------------------- trình duyệt
class Browser:
    """Một phiên Chrome trên service selenium, dùng cho mọi danh mục của một website.

    - Kiểm tra robots.txt trước khi mở trang; chặn request ngầm bị robots.txt cấm (qua CDP).
    - Nghỉ PAGE_DELAY giây giữa các lần mở trang, ACTION_PAUSE giây sau mỗi lần cuộn/bấm.
    - Không đăng nhập, không điền form, không vượt CAPTCHA.
    """

    def __init__(self, origin: str, block_images: bool = False, headless: bool = True):
        """block_images: không tải ảnh (jpg/png/webp/gif) – dùng cho web có danh sách rất dài (hàng trăm thẻ,
        mỗi thẻ một ảnh): trình duyệt nhẹ hơn nhiều và giảm băng thông cho website; dữ liệu giá không nằm trong ảnh."""
        self.origin = origin
        self.block_images = block_images
        # headless=False: Chrome có giao diện, xem trực tiếp qua noVNC http://localhost:7900 (để quay demo)
        self.headless = headless
        self.host = urlsplit(origin).hostname
        self.robots = load_robots(origin)
        self.driver = None
        self._last_open = 0.0

    def __enter__(self) -> "Browser":
        from selenium import webdriver

        opts = webdriver.ChromeOptions()
        if self.headless:
            opts.add_argument("--headless=new")
        opts.add_argument("--window-size=1366,900")
        self.driver = webdriver.Remote(command_executor=SELENIUM_URL, options=opts)
        self.driver.set_page_load_timeout(60)
        patterns = self.robots.block_patterns(self.host)
        if self.block_images:
            patterns = patterns + ["*.jpg*", "*.jpeg*", "*.png*", "*.webp*", "*.gif*"]
        if patterns:
            self._cdp("Network.enable", {})
            self._cdp("Network.setBlockedURLs", {"urls": patterns})
        return self

    def __exit__(self, *exc) -> None:
        if self.driver is not None:
            self.driver.quit()  # không quit thì phiên trên selenium bị treo

    def _cdp(self, cmd: str, params: dict) -> None:
        ex = self.driver.command_executor
        ex._commands["executeCdpCommand"] = ("POST", "/session/$sessionId/goog/cdp/execute")
        self.driver.execute("executeCdpCommand", {"cmd": cmd, "params": params})

    def open(self, url: str, wait_css: str, timeout: int = 45) -> None:
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait

        if urlsplit(url).hostname != self.host:
            raise ValueError(f"URL ngoài website: {url}")
        if self.robots.unavailable:
            raise RobotsUnavailable(f"không tải được {self.origin}/robots.txt (mất mạng hoặc website lỗi tạm thời)")
        if not self.robots.allowed(url):
            raise DisallowedByRobots(url)
        wait = PAGE_DELAY - (time.monotonic() - self._last_open)
        if wait > 0:
            time.sleep(wait)
        self._last_open = time.monotonic()
        from selenium.common.exceptions import TimeoutException

        self.driver.get(url)
        for attempt in (1, 2):  # lần mở đầu tiên của một website đôi khi rất chậm -> tải lại 1 lần
            try:
                WebDriverWait(self.driver, timeout).until(
                    lambda d: d.find_elements(By.CSS_SELECTOR, wait_css),
                    message=f"không thấy sản phẩm ({wait_css}) trên {url}",
                )
                return
            except TimeoutException:
                if attempt == 2:
                    raise
                time.sleep(PAGE_DELAY)
                self.driver.refresh()

    def count(self, css: str) -> int:
        """Đếm bằng JS, chỉ trả về một con số. (find_elements trả về MỌI phần tử qua giao thức WebDriver ->
        trang 1.500 thẻ mà mỗi lần bấm "Xem thêm" lại đếm một lần thì càng về sau càng chậm.)"""
        return int(self.driver.execute_script("return document.querySelectorAll(arguments[0]).length", css) or 0)

    def scroll_until(self, css: str, target: int | None = None, max_rounds: int = 40) -> tuple[int, int]:
        """Cuộn xuống đáy trang đến khi đủ `target` thẻ, hoặc nhiều lần liền không tăng.

        Không biết tổng số: dừng sau 3 lần liền không tăng. Biết tổng mà chưa đủ (trang tải chậm):
        kiên nhẫn hơn – cuộn ngược lên một đoạn rồi xuống lại để kích hoạt tải tiếp, dừng sau 8 lần liền."""
        counts = [self.count(css)]
        rounds, stale = 0, 0
        patience = 8 if target else 3
        while rounds < max_rounds and not (target and counts[-1] >= target):
            if stale:
                self.driver.execute_script("window.scrollBy(0, -1200)")
                time.sleep(0.5)
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight)")
            time.sleep(ACTION_PAUSE)
            rounds += 1
            counts.append(self.count(css))
            stale = stale + 1 if counts[-1] <= counts[-2] else 0
            if stale >= patience:
                break
        return counts[-1], rounds

    def click_more(self, css: str, button_xpath: str, max_clicks: int = 40) -> tuple[int, int]:
        """Bấm nút "Xem thêm" đến khi hết nút, hoặc 2 lần bấm liền không có thêm thẻ."""
        from selenium.webdriver.common.by import By

        clicks, stale = 0, 0
        last = self.count(css)
        while clicks < max_clicks:
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight)")
            time.sleep(ACTION_PAUSE)
            buttons = [b for b in self.driver.find_elements(By.XPATH, button_xpath) if b.is_displayed()]
            if not buttons:
                break
            self.driver.execute_script("arguments[0].scrollIntoView({block:'center'}); arguments[0].click();", buttons[0])
            clicks += 1
            time.sleep(ACTION_PAUSE)
            now = self.count(css)
            stale = stale + 1 if now <= last else 0
            last = now
            if stale >= 2:
                break
        return last, clicks

    def body_text(self) -> str:
        return self.driver.execute_script("return document.body ? document.body.innerText : ''") or ""

    @property
    def html(self) -> str:
        return self.driver.page_source

"""Phần dùng chung cho mọi adapter: HTTP lịch sự (robots.txt, giới hạn tốc độ, thử lại) và lược đồ bản ghi."""

import re
import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

import requests
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0 Safari/537.36"
)


class RetryableHTTPError(Exception):
    """Lỗi tạm thời (429, 5xx, mất kết nối) -> thử lại với thời gian chờ tăng dần."""


class DisallowedByRobots(Exception):
    """URL bị robots.txt cấm -> không tải."""


@dataclass
class ProductRecord:
    """Một sản phẩm tại một website trong một lần thu thập (lược đồ chung cho mọi adapter)."""

    site: str
    category: str
    product_id: str
    product_name: str | None = None
    brand: str | None = None
    product_url: str | None = None
    price: int | None = None            # giá bán hiện tại (VND)
    list_price: int | None = None       # giá niêm yết / giá gốc (VND)
    discount_pct: float | None = None
    promo_type: str | None = None
    promo_end: str | None = None        # thời điểm hết khuyến mãi (ISO, giờ VN)
    in_stock: bool | None = None
    rating: float | None = None
    rating_count: int | None = None
    sold_text: str | None = None        # nguyên văn, ví dụ "Đã bán 26,3k"
    sold_qty: int | None = None         # đã quy đổi, ví dụ 26300
    source_url: str | None = None       # trang danh sách chứa sản phẩm
    payload: dict[str, Any] = field(default_factory=dict)  # bản gốc để truy vết (ELT)


@dataclass
class CategoryResult:
    site: str
    category: str
    records: list[ProductRecord]
    pages_fetched: int
    offer_count: int | None             # tổng số sản phẩm website công bố cho danh mục

    @property
    def coverage_pct(self) -> float | None:
        if not self.offer_count:
            return None
        return round(100 * len(self.records) / self.offer_count, 1)


class RobotsRules:
    """Luật robots.txt cho User-agent '*', so khớp theo chuẩn RFC 9309 / Google:
    hỗ trợ ký tự đại diện '*' và neo cuối '$', luật dài nhất thắng, Allow thắng khi dài bằng nhau.
    (urllib.robotparser không hiểu '*' ở giữa đường dẫn, ví dụ 'Disallow: /*sort=' của FPT Shop.)"""

    def __init__(self, text: str | None, allow_all: bool = False, disallow_all: bool = False):
        self.allow_all, self.disallow_all = allow_all, disallow_all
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
        parsed = urlparse(url)
        target = (parsed.path or "/") + (f"?{parsed.query}" if parsed.query else "")
        best: tuple[int, bool] | None = None
        for allow, path, pattern in self.rules:
            if pattern.match(target):
                candidate = (len(path), allow)
                if best is None or candidate > best:
                    best = candidate
        return True if best is None else best[1]


def parse_money(text: str | None) -> int | None:
    """'3.581.000₫' / '5.590.000 ₫' -> 3581000."""
    if not text:
        return None
    digits = re.sub(r"[^\d]", "", text)
    return int(digits) if digits else None


def parse_sold(text: str | None) -> int | None:
    """'Đã bán 26,3k' -> 26300; 'Đã bán 3.7k' -> 3700; 'Đã bán 3208' -> 3208; '1,2tr' -> 1200000."""
    if not text:
        return None
    m = re.search(r"(\d+(?:[.,]\d+)*)\s*(k|tr|triệu|nghìn)?", text, re.IGNORECASE)
    if not m:
        return None
    num, unit = m.group(1), (m.group(2) or "").lower()
    if unit:
        value = float(num.replace(",", "."))
        return int(round(value * (1_000_000 if unit in ("tr", "triệu") else 1_000)))
    # Không có đơn vị: dấu chấm/phẩy là phân cách hàng nghìn
    return int(re.sub(r"[.,]", "", num))


class BaseCrawler:
    """HTTP session lịch sự: kiểm tra robots.txt, nghỉ giữa các request, thử lại lỗi tạm thời."""

    site: str = ""
    base_url: str = ""

    def __init__(self, delay_seconds: float = 3.0, timeout: int = 30):
        self.delay = delay_seconds
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,*/*",
            "Accept-Language": "vi-VN,vi;q=0.9",
        })
        self._last_request = 0.0
        self.pages_fetched = 0
        self._robots = self._load_robots()

    def _load_robots(self) -> RobotsRules:
        """Tải robots.txt bằng chính session này (User-Agent mặc định của Python bị nhiều website chặn)."""
        resp = self.session.get(f"{self.base_url}/robots.txt", timeout=self.timeout)
        if resp.status_code == 200:
            return RobotsRules(resp.text)
        if 400 <= resp.status_code < 500 and resp.status_code not in (401, 403):
            return RobotsRules(None, allow_all=True)      # không có robots.txt -> không giới hạn
        return RobotsRules(None, disallow_all=True)       # 401/403/5xx -> thận trọng, không tải

    def allowed(self, url: str) -> bool:
        return self._robots.allowed(url)

    def _wait(self) -> None:
        elapsed = time.monotonic() - self._last_request
        if elapsed < self.delay:
            time.sleep(self.delay - elapsed)

    @retry(
        retry=retry_if_exception_type(RetryableHTTPError),
        wait=wait_exponential(multiplier=5, min=5, max=60),
        stop=stop_after_attempt(4),
        reraise=True,
    )
    def fetch(self, url: str) -> str:
        if urlparse(url).netloc != urlparse(self.base_url).netloc:
            raise ValueError(f"URL ngoài website {self.site}: {url}")
        if not self.allowed(url):
            raise DisallowedByRobots(url)
        self._wait()
        try:
            resp = self.session.get(url, timeout=self.timeout)
        except requests.RequestException as exc:
            raise RetryableHTTPError(f"{url}: {exc}") from exc
        finally:
            self._last_request = time.monotonic()
        if resp.status_code == 429 or resp.status_code >= 500:
            raise RetryableHTTPError(f"{url}: HTTP {resp.status_code}")
        resp.raise_for_status()
        self.pages_fetched += 1
        resp.encoding = resp.encoding or "utf-8"
        return resp.text

    def crawl_category(self, category: str, slug: str) -> CategoryResult:
        raise NotImplementedError

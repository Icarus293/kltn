"""Kiểm thử đơn vị cho phần dùng chung của bộ thu thập (plugins/fnb/base.py) và phần đọc kết quả kiểm tra độ mới
dữ liệu (plugins/fnb/alerts.py: freshness_problems).

Chạy trong container Airflow:
    docker cp tests/test_fnb_base.py elt-airflow-scheduler:/tmp/
    docker exec -w /tmp elt-airflow-scheduler python -m unittest -v test_fnb_base
"""
import sys
import unittest
from pathlib import Path

# plugins/ nằm cạnh tests/ trong repo; trong container là /opt/airflow/plugins
for p in (Path(__file__).resolve().parents[1] / "plugins", Path("/opt/airflow/plugins")):
    if p.exists():
        sys.path.insert(0, str(p))

from unittest import mock  # noqa: E402

import requests  # noqa: E402

from fnb.base import (NetworkUnavailable, RobotsRules, RobotsUnavailable, discount_pct,  # noqa: E402
                      image_url, is_network_error, is_no_products_error, is_partial, is_temporary_error,
                      load_robots, parse_money)


class TestParseMoney(unittest.TestCase):
    def test_dau_cham_phan_cach(self):
        self.assertEqual(parse_money("19.300₫"), 19300)

    def test_dau_phay_phan_cach(self):
        self.assertEqual(parse_money("1,250,000 đ"), 1250000)

    def test_gia_nho_khong_phan_cach(self):
        # lỗi thực tế đã gặp: sản phẩm giá 700 đồng từng không đọc được
        self.assertEqual(parse_money("700₫"), 700)

    def test_chu_vnd(self):
        self.assertEqual(parse_money("Giá: 89.000 VNĐ"), 89000)

    def test_lay_gia_dau_tien(self):
        self.assertEqual(parse_money("26.000đ 29.000đ"), 26000)

    def test_khong_co_gia(self):
        self.assertIsNone(parse_money("Liên hệ"))
        self.assertIsNone(parse_money(None))
        self.assertIsNone(parse_money(""))


class TestDiscountPct(unittest.TestCase):
    def test_co_giam(self):
        self.assertEqual(discount_pct(15000, 20000), 25.0)

    def test_khong_giam_hoac_thieu_gia(self):
        self.assertIsNone(discount_pct(20000, 20000))
        self.assertIsNone(discount_pct(20000, 15000))
        self.assertIsNone(discount_pct(None, 20000))


ROBOTS = """
User-agent: Googlebot
Disallow: /

User-agent: *
Disallow: /api/
Disallow: /sp/*
Disallow: /*?sort=
Disallow: /*.pdf$
Allow: /api/public/
"""


class TestRobotsRules(unittest.TestCase):
    def setUp(self):
        self.r = RobotsRules(ROBOTS)

    def test_duong_dan_khong_bi_cam(self):
        self.assertTrue(self.r.allowed("https://example.vn/rau-cu"))

    def test_cam_theo_tien_to(self):
        self.assertFalse(self.r.allowed("https://example.vn/api/products"))

    def test_ky_tu_dai_dien(self):
        self.assertFalse(self.r.allowed("https://example.vn/sp/rau-muong-123"))
        self.assertFalse(self.r.allowed("https://example.vn/rau-cu?sort=price"))

    def test_neo_cuoi_dong(self):
        self.assertFalse(self.r.allowed("https://example.vn/catalog.pdf"))
        self.assertTrue(self.r.allowed("https://example.vn/catalog.pdf?v=2"))

    def test_luat_dai_nhat_thang(self):
        # Allow /api/public/ dài hơn Disallow /api/ -> được phép
        self.assertTrue(self.r.allowed("https://example.vn/api/public/menu"))

    def test_chi_ap_dung_nhom_dau_sao(self):
        # nhóm Googlebot cấm toàn bộ nhưng không áp dụng cho User-agent '*'
        self.assertTrue(self.r.allowed("https://example.vn/"))

    def test_mau_chan_request_ngam(self):
        pats = self.r.block_patterns("example.vn")
        self.assertIn("*://example.vn/api/*", pats)
        self.assertNotIn("*://example.vn/api/public/*", pats)

    def test_khong_co_robots(self):
        self.assertTrue(RobotsRules(None).allowed("https://example.vn/bat-ky"))
        self.assertFalse(RobotsRules(None, disallow_all=True).allowed("https://example.vn/"))


def _resp(status: int, text: str = ""):
    r = mock.Mock()
    r.status_code, r.text = status, text
    return r


class TestLoadRobots(unittest.TestCase):
    """Lỗi thực tế 09/12/2026: máy mất mạng lúc chạy -> cả 8 website bị coi là robots.txt cấm."""

    def test_mat_mang_danh_dau_tam_thoi(self):
        with mock.patch("fnb.base.requests.get", side_effect=requests.ConnectionError("no network")) as g:
            r = load_robots("https://example.vn", retry_delays=(0, 0))
        self.assertEqual(g.call_count, 3)                      # thử lại trước khi bỏ cuộc
        self.assertTrue(r.unavailable)                         # tạm thời, không phải website cấm
        self.assertFalse(r.allowed("https://example.vn/rau-cu"))   # vẫn không thu thập (RFC 9309)

    def test_mang_hoi_phuc_khi_thu_lai(self):
        side = [requests.ConnectionError("blip"), _resp(200, "User-agent: *\nDisallow: /api/")]
        with mock.patch("fnb.base.requests.get", side_effect=side):
            r = load_robots("https://example.vn", retry_delays=(0, 0))
        self.assertFalse(r.unavailable)
        self.assertTrue(r.allowed("https://example.vn/rau-cu"))

    def test_loi_5xx_la_tam_thoi_403_la_chan_that(self):
        with mock.patch("fnb.base.requests.get", return_value=_resp(503)):
            self.assertTrue(load_robots("https://example.vn", retry_delays=(0, 0)).unavailable)
        with mock.patch("fnb.base.requests.get", return_value=_resp(403)):
            r = load_robots("https://example.vn", retry_delays=(0, 0))
        self.assertFalse(r.unavailable)
        self.assertFalse(r.allowed("https://example.vn/"))


class _FakeDriver:
    """Trang GO! giả: mỗi lần bấm "Xem thêm" thêm `step` thẻ, đến `total` thì hết nút."""

    def __init__(self, total, step=14):
        self.cards, self.total, self.step = step, total, step

    def find_elements(self, by, xpath):
        return ["nút"] if self.cards < self.total else []

    def execute_script(self, script, *args):
        if "click()" in script:
            self.cards = min(self.total, self.cards + self.step)
        if "querySelectorAll" in script:
            return self.cards


class TestGoLoadAll(unittest.TestCase):
    def setUp(self):
        from fnb import base, sieuthigo
        self.sieuthigo = sieuthigo
        self.browser = base.Browser.__new__(base.Browser)   # không mở Chrome thật
        patcher = mock.patch.object(sieuthigo.time, "sleep")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_het_nut_thi_dung_khong_cham_tran(self):
        self.browser.driver = _FakeDriver(total=300)
        r = self.sieuthigo._load_all(self.browser)
        self.assertEqual(r["items_seen"], 300)
        self.assertFalse(r["capped"])
        self.assertEqual(len(r["click_secs"]), r["actions"])

    def test_cham_tran_thi_danh_dau_capped(self):
        self.browser.driver = _FakeDriver(total=5000)
        r = self.sieuthigo._load_all(self.browser, max_clicks=10)
        self.assertEqual(r["actions"], 10)
        self.assertTrue(r["capped"])
        self.assertEqual(r["items_seen"], 14 * 11)


class TestIsPartial(unittest.TestCase):
    """Cào thiếu so với lịch sử -> lượt sau cào lại (09/12/2026: Co.op 320/607, Kingfoodmart 393/~690)."""

    def test_real_cases_09_12(self):
        self.assertTrue(is_partial(320, 607, 4))
        self.assertTrue(is_partial(393, 617, 4))

    def test_normal_fluctuation_is_not_partial(self):
        self.assertFalse(is_partial(500, 607, 4))     # 82%
        self.assertFalse(is_partial(1483, 301, 4))   # nhiều hơn

    def test_small_category_or_short_history_ignored(self):
        self.assertFalse(is_partial(15, 28, 4))      # trung vị < 30
        self.assertFalse(is_partial(100, 607, 1))    # mới 1 ngày lịch sử
        self.assertFalse(is_partial(100, None, 0))   # danh mục mới


class TestNetworkErrors(unittest.TestCase):
    """Lỗi mạng là lỗi tạm thời: thử lại, không tính vào giới hạn bỏ qua trong ngày (sự cố 09/12/2026)."""

    def test_chrome_network_codes(self):
        self.assertTrue(is_network_error(Exception("unknown error: net::ERR_NAME_NOT_RESOLVED")))
        self.assertTrue(is_network_error(Exception("net::ERR_INTERNET_DISCONNECTED")))
        self.assertTrue(is_network_error(NetworkUnavailable("x")))
        self.assertTrue(is_network_error(RobotsUnavailable("x")))

    def test_not_network(self):
        # trang chậm / trống có thể là lỗi thật của website -> không coi là mất mạng
        self.assertFalse(is_network_error(Exception("script timeout")))
        self.assertFalse(is_network_error(Exception("không thấy sản phẩm")))

    def test_temporary_marker(self):
        self.assertTrue(is_temporary_error("RuntimeError: cào lỗi: NetworkUnavailable: WebDriverException: ..."))
        self.assertTrue(is_temporary_error("RobotsUnavailable: không tải được robots.txt"))
        self.assertFalse(is_temporary_error("RuntimeError: cào lỗi: DisallowedByRobots: https://..."))
        self.assertFalse(is_temporary_error(None))


class _PageDriver:
    """Trang giả cho Browser.open: `cards` = số thẻ quen (CARD), `links` = các href sản phẩm trên trang."""

    def __init__(self, cards=0, links=()):
        self.cards, self.links = cards, list(links)

    def get(self, url):
        pass

    def refresh(self):
        pass

    def find_elements(self, by, css):
        if css == "CARD":
            return ["thẻ"] * self.cards
        if css == "LINK":
            return self.links
        return []

    def execute_script(self, script, *args):
        if "new Set" in script:
            return len(set(self.links))
        if "querySelectorAll" in script:
            return self.cards if args[0] == "CARD" else 0


class TestLayoutFallback(unittest.TestCase):
    """16/12/2026 Lotte Mart đổi giao diện: thẻ quen biến mất nhưng link sản phẩm vẫn còn (bước A),
    và lỗi "không thấy sản phẩm" được nhận ra để dừng sớm website (bước B)."""

    def setUp(self):
        from fnb import base
        self.base = base
        self.browser = base.Browser.__new__(base.Browser)   # không mở Chrome thật
        self.browser.host, self.browser.origin = "shop.vn", "https://shop.vn"
        self.browser.robots = RobotsRules(None, allow_all=True)
        self.browser._last_open, self.browser.link_css, self.browser.fallback = 0.0, "LINK", False
        patcher = mock.patch.object(base.time, "sleep")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_quen_con_thi_khong_du_phong(self):
        self.browser.driver = _PageDriver(cards=5, links=["/p/1", "/p/2"])
        self.browser.open("https://shop.vn/c/1", "CARD")
        self.assertFalse(self.browser.fallback)
        self.assertEqual(self.browser.count("CARD"), 5)

    def test_chi_con_link_thi_du_phong_va_dem_link_khac_nhau(self):
        # mỗi sản phẩm 2 link (ảnh + tên) và lặp ở 2 bố cục -> vẫn đếm đúng 3 sản phẩm
        self.browser.driver = _PageDriver(cards=0, links=["/p/1", "/p/1", "/p/2", "/p/2", "/p/3", "/p/1"])
        self.browser.open("https://shop.vn/c/1", "CARD")
        self.assertTrue(self.browser.fallback)
        self.assertEqual(self.browser.count("CARD"), 3)

    def test_khong_co_gi_thi_loi_khong_thay_san_pham(self):
        from selenium.common.exceptions import TimeoutException
        self.browser.driver = _PageDriver()
        with self.assertRaises(TimeoutException) as ctx:
            self.browser.open("https://shop.vn/c/1", "CARD", timeout=0.05)
        self.assertTrue(is_no_products_error(ctx.exception))

    def test_loi_mang_khong_tinh_la_doi_giao_dien(self):
        self.assertFalse(is_no_products_error(Exception("không thấy sản phẩm – net::ERR_NAME_NOT_RESOLVED")))
        self.assertFalse(is_no_products_error(Exception("script timeout")))


LOTTE_CARD = """
<article><div class="product-card-body">
  <a title="Cà rốt 500G" href="/vi-nsg/product/ca-rot-2292070000006-p63021"><img src="x.jpg"></a></div>
  <a href="/vi-nsg/product/ca-rot-2292070000006-p63021">Cà rốt 500G</a>
  <div><div><img src="/renewal/images/star-red.svg"><span>5.0</span></div>
       <div><img src="/renewal/images/tw-icon-messages.svg"><span>9</span></div>
       <div><img src="/renewal/images/tw-icon-eye.svg"><span>1.819</span></div></div>
  <del>26.950 ₫</del><span class="tw:sr-only">Giá gốc</span>
  <span class="tw:text-price tw:text-primary-red">19.950 ₫</span><span>-26%</span>
</article>"""


class TestLotteParse(unittest.TestCase):
    """Giao diện Lotte Mart từ 16/12/2026: mỗi sản phẩm có ở cả lưới máy tính lẫn danh sách điện thoại."""

    def test_tach_mot_lan_du_truong(self):
        from fnb import lottemart
        html = (f'<p>Rau Củ 255 sản phẩm</p><div class="tw:hidden tw:md:grid">{LOTTE_CARD}</div>'
                f'<div class="tw:flex tw:md:hidden">{LOTTE_CARD}</div>')
        r = lottemart.parse(html, "rau_cu", "rau-cu-c3")
        self.assertEqual(len(r.records), 1)
        p = r.records[0]
        self.assertEqual((p.product_id, p.product_name), ("p63021", "Cà rốt 500G"))
        self.assertEqual((p.price, p.list_price, p.discount_pct), (19950, 26950, 26.0))
        self.assertEqual((p.rating, p.rating_count, p.view_count), (5.0, 9, 1819))
        self.assertEqual(r.offer_count, 255)


class TestImageUrl(unittest.TestCase):
    """Link ảnh sản phẩm: bỏ ảnh giữ chỗ / biểu tượng, đổi đường dẫn tương đối thành tuyệt đối."""

    def _card(self, html):
        from bs4 import BeautifulSoup
        return BeautifulSoup(html, "lxml").div

    def test_bo_anh_giu_cho_va_icon(self):
        card = self._card('<div><img src="/renewal/images/lotte-default-thump.png"><img src="/icon/eye.svg">'
                          '<img src="/media/catalog/product/a.jpg"></div>')
        self.assertEqual(image_url(card, "https://www.lottemart.vn"), "https://www.lottemart.vn/media/catalog/product/a.jpg")

    def test_data_src_va_khong_co_anh(self):
        self.assertEqual(image_url(self._card('<div><img data-src="https://cdn.x/p.webp"></div>'), "https://x"),
                         "https://cdn.x/p.webp")
        self.assertIsNone(image_url(self._card('<div><img src="https://x/images/ui/go_place_holder_new.png"></div>'),
                                    "https://x"))

    def test_tim_o_the_cha(self):
        soup = self._card('<div><img src="https://cdn.x/p.png"><span><b>Tên</b></span></div>')
        inner = soup.span
        self.assertIsNone(image_url(inner, "https://x"))
        self.assertEqual(image_url(inner, "https://x", max_up=1), "https://cdn.x/p.png")


class TestFreshness(unittest.TestCase):
    """Đọc kết quả `dbt source freshness` (target/sources.json) để quyết định có cảnh báo không."""

    CRIT = {"warn_after": {"count": 30, "period": "hour"}, "error_after": {"count": 72, "period": "hour"}}

    def _res(self, status, hours=None, **extra):
        r = {"unique_id": "source.elt_datn.raw.fnb_product_snapshot", "status": status, "criteria": self.CRIT}
        if hours is not None:
            r["max_loaded_at_time_ago_in_s"] = hours * 3600
        return {"results": [dict(r, **extra)]}

    def test_dat_thi_khong_canh_bao(self):
        from fnb.alerts import freshness_problems
        self.assertEqual(freshness_problems(self._res("pass", 9.2)), [])

    def test_vuot_nguong_canh_bao_va_loi(self):
        from fnb.alerts import freshness_problems
        w = freshness_problems(self._res("warn", 40))[0]
        self.assertEqual((w["source"], w["status"], w["hours"], w["warn_h"], w["error_h"]),
                         ("raw.fnb_product_snapshot", "warn", 40.0, 30, 72))
        self.assertEqual(freshness_problems(self._res("error", 80))[0]["status"], "error")

    def test_loi_khi_chay_van_bao(self):
        from fnb.alerts import freshness_problems, freshness_text
        p = freshness_problems(self._res("runtime error", error="relation does not exist"))
        self.assertIsNone(p[0]["hours"])
        self.assertIn("không kiểm tra được", freshness_text(p))


if __name__ == "__main__":
    unittest.main()

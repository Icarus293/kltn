"""Kiểm thử đơn vị cho phần dùng chung của bộ thu thập (plugins/fnb/base.py).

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
                      is_network_error, is_partial, is_temporary_error, load_robots, parse_money)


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


if __name__ == "__main__":
    unittest.main()

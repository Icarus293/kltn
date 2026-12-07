"""Kiểm thử đơn vị cho phần dùng chung của bộ thu thập (plugins/fnb/base.py).

Chạy trong container Airflow:
    docker cp tests/test_fnb_base.py elt-airflow-scheduler:/tmp/
    docker exec elt-airflow-scheduler python -m unittest -v /tmp/test_fnb_base.py
"""
import sys
import unittest
from pathlib import Path

# plugins/ nằm cạnh tests/ trong repo; trong container là /opt/airflow/plugins
for p in (Path(__file__).resolve().parents[1] / "plugins", Path("/opt/airflow/plugins")):
    if p.exists():
        sys.path.insert(0, str(p))

from fnb.base import RobotsRules, discount_pct, parse_money  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()

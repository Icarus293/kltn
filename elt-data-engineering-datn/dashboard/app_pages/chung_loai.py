"""Sản phẩm mới & ngừng bán – nội dung ở sections/chung_loai.py."""

import ui
from sections import chung_loai

ui.page_header("Sản phẩm mới & ngừng bán", eyebrow="Phân tích hàng hóa")
chung_loai.render()

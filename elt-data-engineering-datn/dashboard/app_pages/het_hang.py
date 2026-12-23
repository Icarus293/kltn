"""Tình trạng hết hàng – nội dung ở sections/het_hang.py; cuối trang: kết hợp tín hiệu "hết ở đây – còn ở đâu"
(sections/thay_the.py)."""

import ui
from sections import het_hang, thay_the

ui.page_header("Tình trạng hết hàng", eyebrow="Phân tích hàng hóa")
res = het_hang.render()
if res:
    thay_the.render(*res)

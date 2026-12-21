"""So giá cùng mặt hàng: so giá CÙNG MỘT mặt hàng giữa các siêu thị (mart_product_match) và tính tổng giỏ hàng."""

import streamlit as st

import ui
from sections import cung_san_pham, gio_hang

ui.page_header("So giá cùng mặt hàng", chips=["Mặt hàng = sản phẩm <b>giống hệt nhau</b> bán ở ít nhất 2 siêu thị"])
t1, t2 = st.tabs(["Bảng so giá", "Giỏ hàng"])
with t1:
    cung_san_pham.render()
with t2:
    gio_hang.render()

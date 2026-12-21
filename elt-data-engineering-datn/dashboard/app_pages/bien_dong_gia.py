"""Biến động & nhịp độ giá: tab "Theo ngày" (đổi giá so với lần trước) và tab "Nhịp độ" (lịch đổi giá, khuyến mãi)."""

import streamlit as st

import ui
from sections import bien_dong, nhip_do

ui.page_header("Biến động & nhịp độ giá")
t1, t2 = st.tabs(["Theo ngày", "Nhịp độ đổi giá & khuyến mãi"])
with t1:
    bien_dong.render()
with t2:
    nhip_do.render()

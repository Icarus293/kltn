"""So sánh siêu thị: tab "Theo nhóm hàng" (5 siêu thị, đơn giá trung vị) và tab "Hai siêu thị" (đặt hai nơi cạnh nhau)."""

import streamlit as st

import ui
from sections import doi_dau, so_sanh_nhom

ui.page_header("So sánh siêu thị")
t1, t2 = st.tabs(["Theo nhóm hàng", "Hai siêu thị"])
with t1:
    so_sanh_nhom.render()
with t2:
    doi_dau.render()

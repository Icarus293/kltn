"""Dashboard giá thực phẩm & đồ uống – điểm vào (multipage, st.navigation).

Đọc tầng marts từ file DuckDB do DAG `crawl_fnb` (task load_duckdb) ghi ra; mỗi trang ở app_pages/.
Chạy: container `elt-dashboard` (docker compose up -d) -> http://localhost:8501
"""

import streamlit as st

from data import require_data

st.set_page_config(page_title="Giá thực phẩm & đồ uống", page_icon=":material/shopping_basket:", layout="wide")
require_data()

nav = st.navigation({
    "Phân tích giá": [
        st.Page("app_pages/tong_quan.py", title="Tổng quan", icon=":material/dashboard:", default=True),
        st.Page("app_pages/so_sanh.py", title="So sánh siêu thị", icon=":material/compare_arrows:"),
        st.Page("app_pages/khuyen_mai.py", title="Khuyến mãi", icon=":material/sell:"),
        st.Page("app_pages/bien_dong_gia.py", title="Biến động giá", icon=":material/trending_up:"),
        st.Page("app_pages/menu_fnb.py", title="Menu F&B", icon=":material/lunch_dining:"),
    ],
    "Vận hành": [
        st.Page("app_pages/chat_luong.py", title="Chất lượng pipeline", icon=":material/monitor_heart:"),
    ],
})

with st.sidebar:
    st.caption(":material/database: Nguồn: Bách Hóa Xanh, Lotte Mart (kho vi-nsg), Lotteria – dữ liệu công khai, "
               "thu thập tự động mỗi ngày bằng Airflow + Selenium, biến đổi bằng dbt.")

nav.run()

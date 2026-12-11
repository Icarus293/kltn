"""Dashboard giá thực phẩm & đồ uống – điểm vào (multipage, st.navigation).

Đọc tầng marts từ file DuckDB do DAG `crawl_fnb` (task load_duckdb) ghi ra; mỗi trang ở app_pages/.
Đăng nhập + phân quyền theo bộ phận: auth.py (tài khoản trong DASHBOARD_USERS, quyền theo trang ở PAGE_ROLES).
Bộ lọc chung ở thanh bên: data.py. Chạy: container `elt-dashboard` -> http://localhost:8501
"""

import streamlit as st

from auth import account_box, can_view, require_login
from data import global_filters, require_data

st.set_page_config(page_title="Giá thực phẩm & đồ uống", page_icon=":material/shopping_basket:", layout="wide")
auth = require_login()          # chưa đăng nhập -> form đăng nhập, dừng ở đây
require_data()

# (nhóm menu, khóa trang, tiêu đề, biểu tượng) – khóa trang = tên tệp trong app_pages/
PAGES = [
    ("Phân tích giá", "tong_quan", "Tổng quan", ":material/dashboard:"),
    ("Phân tích giá", "so_sanh", "So sánh siêu thị", ":material/compare_arrows:"),
    ("Phân tích giá", "cung_san_pham", "So giá cùng sản phẩm", ":material/join_inner:"),
    ("Phân tích giá", "khuyen_mai", "Khuyến mãi", ":material/sell:"),
    ("Phân tích giá", "bien_dong_gia", "Biến động giá", ":material/trending_up:"),
    ("Phân tích giá", "nhip_do_gia", "Nhịp độ giá & KM", ":material/calendar_month:"),
    ("Phân tích giá", "menu_fnb", "Menu F&B", ":material/lunch_dining:"),
    ("Vận hành", "chat_luong", "Chất lượng pipeline", ":material/monitor_heart:"),
    ("Vận hành", "phan_quyen", "Tài khoản & phân quyền", ":material/admin_panel_settings:"),
]
nav_pages: dict[str, list] = {}
for section, key, title, icon in PAGES:
    if can_view(auth["role"], key):             # trang không được phép: không có trong menu, không mở được
        nav_pages.setdefault(section, []).append(
            st.Page(f"app_pages/{key}.py", title=title, icon=icon, default=not nav_pages))
nav = st.navigation(nav_pages)

with st.sidebar:
    account_box(auth)
    st.divider()
    global_filters()
    st.divider()
    st.caption(":material/database: Nguồn: 5 siêu thị (Bách Hóa Xanh, Co.op Online, Lotte Mart, Kingfoodmart, "
               "Siêu thị GO!) và 3 chuỗi F&B – dữ liệu công khai, thu thập tự động mỗi ngày bằng Airflow + Selenium, "
               "biến đổi bằng dbt.")

nav.run()

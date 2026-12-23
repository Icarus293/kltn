"""Dashboard giá thực phẩm & đồ uống – điểm vào (multipage, st.navigation).

Đọc tầng marts từ file DuckDB do DAG `crawl_fnb` (task load_duckdb) ghi ra; mỗi trang ở app_pages/.
Đăng nhập + phân quyền theo bộ phận: auth.py (tài khoản trong DASHBOARD_USERS, quyền theo trang ở PAGE_ROLES).
Bộ lọc chung ở thanh bên: data.py. Giao diện: bộ quy tắc chung ở đầu ui.py (một giao diện sáng theo nhận diện Văn Lang)
ở ui.py. Chạy: container `elt-dashboard` -> http://localhost:8501
"""

import streamlit as st

import ui
from auth import can_view, require_login
from data import DATE_PAGES, SITE_PAGES, global_filters, require_data
from panel import right_panel
from topbar import sidebar_footer, top_bar

st.set_page_config(page_title="Hệ thống ELT – dữ liệu giá TMĐT", page_icon="static/logos/vlu.png", layout="wide")
st.logo("static/logos/vlu.png", size="large", icon_image="static/logos/vlu.png")
st.session_state["_card_n"] = 0
ui.inject_css()
auth = require_login()          # chưa đăng nhập -> form đăng nhập, dừng ở đây
require_data()

# (nhóm menu, khóa trang, tiêu đề, biểu tượng) – khóa trang = tên tệp trong app_pages/.
# Trang gộp dùng tab; phần nội dung dùng chung nằm ở sections/.
PAGES = [
    ("", "gioi_thieu", "Giới thiệu", ":material/home:"),
    ("Phân tích giá", "tong_quan", "Tổng quan", ":material/dashboard:"),
    ("Phân tích giá", "thuong_hieu", "Phân tích từng siêu thị", ":material/storefront:"),
    ("Phân tích giá", "so_sanh", "So sánh siêu thị", ":material/compare_arrows:"),
    ("Phân tích giá", "cung_san_pham", "So giá cùng mặt hàng", ":material/join_inner:"),
    ("Phân tích giá", "khuyen_mai", "Khuyến mãi", ":material/sell:"),
    ("Phân tích giá", "bien_dong_gia", "Biến động & nhịp độ giá", ":material/trending_up:"),
    ("Phân tích giá", "menu_fnb", "Menu F&B", ":material/lunch_dining:"),
    ("Phân tích hàng hóa", "hang_hoa", "Tổng quan hàng hóa", ":material/inventory_2:"),
    ("Phân tích hàng hóa", "het_hang", "Tình trạng hết hàng", ":material/remove_shopping_cart:"),
    ("Phân tích hàng hóa", "chung_loai", "Sản phẩm mới & ngừng bán", ":material/swap_vert:"),
    ("Phân tích hàng hóa", "quan_tam", "Mức độ quan tâm", ":material/visibility:"),
    ("Quản trị", "chat_luong", "Giám sát vận hành", ":material/monitor_heart:"),
    ("Quản trị", "phan_quyen", "Tài khoản & phân quyền", ":material/admin_panel_settings:"),
]
nav_pages: dict[str, list] = {}
for section, key, title, icon in PAGES:
    if can_view(auth["role"], key):             # trang không được phép: không có trong menu, không mở được
        nav_pages.setdefault(section, []).append(
            st.Page(f"app_pages/{key}.py", title=title, icon=icon, default=not nav_pages))
nav = st.navigation(nav_pages)

st.session_state["_page"] = nav.title
if nav.title != "Giới thiệu":                  # trang Giới thiệu không có thanh trên
    top_bar(auth)
with st.sidebar:
    if nav.title in SITE_PAGES:                 # bộ lọc chỉ hiện ở trang có dùng nó
        global_filters()
    sidebar_footer()
if nav.title in DATE_PAGES:                     # lịch dữ liệu (chọn ngày) chỉ ở trang có dùng ngày
    right_panel()

nav.run()

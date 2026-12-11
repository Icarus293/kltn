"""Tài khoản & phân quyền (chỉ Quản trị): danh sách tài khoản và ma trận vai trò × trang.

Chỉ hiển thị, không sửa: tài khoản khai báo trong DASHBOARD_USERS (docker/.env), quyền theo trang ở auth.PAGE_ROLES.
"""

import pandas as pd
import streamlit as st

import ui
from auth import PAGE_ROLES, ROLES, load_users

ui.page_header("Tài khoản & phân quyền", ":material/admin_panel_settings:",
               "phân quyền theo **bộ phận**: mỗi vai trò chỉ thấy các trang phục vụ công việc của mình")

PAGE_TITLES = {"tong_quan": "Tổng quan", "so_sanh": "So sánh siêu thị", "cung_san_pham": "So giá cùng sản phẩm",
               "khuyen_mai": "Khuyến mãi", "bien_dong_gia": "Biến động giá",
               "nhip_do_gia": "Nhịp độ giá & KM", "menu_fnb": "Menu F&B",
               "chat_luong": "Chất lượng pipeline", "phan_quyen": "Tài khoản & phân quyền"}

users = load_users()
left, right = st.columns([2, 3], gap="medium")
with left.container(border=True, height="stretch"):
    ui.card_title("Tài khoản", f"{len(users)} tài khoản · mật khẩu chỉ lưu dạng băm PBKDF2-SHA256", ":material/group:")
    st.dataframe(pd.DataFrame([{"Tên đăng nhập": u, "Vai trò": ROLES[v["role"]][0]} for u, v in users.items()]),
                 hide_index=True, alt="Danh sách tài khoản dashboard")
with right.container(border=True, height="stretch"):
    ui.card_title("Vai trò", "Bộ phận và nhu cầu sử dụng", ":material/badge:")
    st.dataframe(pd.DataFrame([{"Vai trò": label, "Dùng để": desc,
                                "Số trang": sum(r in roles for roles in PAGE_ROLES.values())}
                               for r, (label, desc) in ROLES.items()]),
                 hide_index=True, alt="Các vai trò",
                 column_config={"Dùng để": st.column_config.TextColumn(width="large")})

with st.container(border=True):
    ui.card_title("Ma trận phân quyền", "✓ = vai trò được xem trang; trang không được phép không hiện trong menu",
                  ":material/grid_on:")
    matrix = pd.DataFrame({ROLES[r][0]: ["✓" if r in PAGE_ROLES[p] else "" for p in PAGE_ROLES] for r in ROLES},
                          index=[PAGE_TITLES.get(p, p) for p in PAGE_ROLES])
    st.dataframe(matrix.rename_axis("Trang").reset_index(), hide_index=True, alt="Ma trận vai trò và trang")
st.caption(":material/info: Thêm / đổi tài khoản: sửa DASHBOARD_USERS trong docker/.env (tạo hash bằng "
           "`python auth.py hash \"mật-khẩu\"`) rồi khởi động lại container dashboard.")

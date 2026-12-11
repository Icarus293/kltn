"""Đăng nhập và phân quyền theo bộ phận cho dashboard (PBKDF2-SHA256 của hashlib, không cần thư viện ngoài).

Tài khoản khai báo trong biến môi trường DASHBOARD_USERS (đặt trong docker/.env, KHÔNG commit):
    DASHBOARD_USERS=admin:admin:<hash>;user:quan_ly:<hash>;...
    – mỗi tài khoản "tên:vai_trò:hash", cách nhau dấu ";"; vai trò: một khóa của ROLES bên dưới
Tạo hash cho một mật khẩu:
    docker exec elt-dashboard python auth.py hash "mat-khau-moi"
Không khai báo DASHBOARD_USERS -> dashboard mở tự do như trước (chế độ phát triển), có ghi chú ở thanh bên.

Quyền tính theo TRANG (ROLE_PAGES): mỗi vai trò ứng với một bộ phận trong doanh nghiệp bán lẻ / F&B, chỉ thấy các
trang phục vụ công việc của bộ phận đó. Trang không được phép thì không hiện trong menu và không mở được.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import sys
import time

# vai trò -> (tên hiển thị, mô tả công việc)
ROLES = {
    "admin":     ("Quản trị hệ thống", "Vận hành hệ thống dữ liệu: xem mọi trang, chất lượng pipeline, danh sách tài khoản"),
    "quan_ly":   ("Ban quản lý", "Nắm toàn cảnh thị trường để ra quyết định: mọi trang phân tích"),
    "dinh_gia":  ("Định giá & thu mua", "Đặt giá bán, đàm phán nhập hàng: so sánh giá, cùng sản phẩm, khuyến mãi, biến động, nhịp độ giá"),
    "marketing": ("Marketing", "Lên chương trình khuyến mãi: khuyến mãi, biến động và nhịp độ giá, menu F&B"),
    "fnb":       ("Kinh doanh F&B", "Định giá món, combo của chuỗi F&B: menu F&B"),
    "viewer":    ("Khách (demo)", "Xem thử: tổng quan và so sánh giá"),
}
# trang -> các vai trò được xem (khóa trang = tên tệp trong app_pages/)
PAGE_ROLES = {
    "tong_quan":     {"admin", "quan_ly", "dinh_gia", "marketing", "fnb", "viewer"},
    "so_sanh":       {"admin", "quan_ly", "dinh_gia", "viewer"},
    "cung_san_pham": {"admin", "quan_ly", "dinh_gia", "viewer"},
    "khuyen_mai":    {"admin", "quan_ly", "dinh_gia", "marketing"},
    "bien_dong_gia": {"admin", "quan_ly", "dinh_gia", "marketing"},
    "nhip_do_gia":   {"admin", "quan_ly", "dinh_gia", "marketing"},
    "menu_fnb":      {"admin", "quan_ly", "marketing", "fnb"},
    "chat_luong":    {"admin"},
    "phan_quyen":    {"admin"},
}


def can_view(role: str, page: str) -> bool:
    return role in PAGE_ROLES.get(page, set())


# Xuất Excel: mọi bộ phận nội bộ; tài khoản khách (demo) chỉ được xem, không tải dữ liệu về
EXPORT_ROLES = {"admin", "quan_ly", "dinh_gia", "marketing", "fnb"}


def can_export(auth: dict | None) -> bool:
    """auth = st.session_state['auth']; None = chế độ phát triển (không khai báo DASHBOARD_USERS) -> cho phép."""
    return auth is None or auth.get("role") in EXPORT_ROLES
ITERATIONS = 200_000


def hash_password(password: str, iterations: int = ITERATIONS) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), iterations)
    return f"pbkdf2_sha256.{iterations}.{salt}.{dk.hex()}"   # dấu chấm: tránh "$" bị Docker Compose hiểu là biến


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iterations, salt, digest = stored.split(".")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations))
        return hmac.compare_digest(dk.hex(), digest)
    except (ValueError, TypeError):
        return False


def load_users() -> dict[str, dict]:
    """{tên: {"role": ..., "hash": ...}} từ DASHBOARD_USERS; bỏ qua mục sai định dạng / vai trò lạ."""
    users = {}
    for item in (os.environ.get("DASHBOARD_USERS") or "").split(";"):
        parts = item.strip().split(":", 2)
        if len(parts) == 3 and parts[1] in ROLES and parts[2].startswith("pbkdf2_sha256."):
            users[parts[0].strip().lower()] = {"role": parts[1], "hash": parts[2].strip()}
    return users


# --------------------------------------------------------------------------- giao diện Streamlit
def require_login():
    """Trả về {"user", "role"} của phiên hiện tại; chưa đăng nhập thì hiện form và dừng trang.
    Không cấu hình tài khoản -> trả về quyền admin (chế độ phát triển)."""
    import streamlit as st

    users = load_users()
    if not users:
        return {"user": None, "role": "admin"}
    auth = st.session_state.get("auth")
    if auth and auth["user"] in users:
        return auth

    _, mid, _ = st.columns([1, 1.2, 1])
    with mid:
        st.markdown("<div style='height:8vh'></div>", unsafe_allow_html=True)
        st.title(":material/shopping_basket: Giá thực phẩm & đồ uống")
        st.caption("Dashboard của hệ thống ELT theo dõi giá trên kênh TMĐT. Vui lòng đăng nhập.")
        with st.form("login", border=True):
            name = st.text_input("Tên đăng nhập", autocomplete="username")
            pw = st.text_input("Mật khẩu", type="password", autocomplete="current-password")
            ok = st.form_submit_button("Đăng nhập", type="primary", width="stretch")
        if ok:
            u = users.get((name or "").strip().lower())
            if u and verify_password(pw or "", u["hash"]):
                st.session_state["auth"] = {"user": name.strip().lower(), "role": u["role"]}
                st.session_state.pop("login_fail", None)
                st.rerun()
            # chậm dần sau mỗi lần sai để hạn chế dò mật khẩu
            fails = st.session_state.get("login_fail", 0) + 1
            st.session_state["login_fail"] = fails
            time.sleep(min(2 ** (fails - 1), 8))
            st.error("Sai tên đăng nhập hoặc mật khẩu.", icon=":material/lock:")
    st.stop()


def account_box(auth: dict) -> None:
    """Thông tin tài khoản + nút đăng xuất ở thanh bên."""
    import streamlit as st

    if auth["user"] is None:
        st.caption(":material/lock_open: Chưa bật đăng nhập (chưa khai báo DASHBOARD_USERS).")
        return
    c1, c2 = st.columns([3, 2], vertical_alignment="center")
    c1.markdown(f":material/account_circle: **{auth['user']}**  \n:gray[{ROLES[auth['role']][0]}]")
    if c2.button("Đăng xuất", icon=":material/logout:", width="stretch"):
        for k in ("auth", "login_fail"):
            st.session_state.pop(k, None)
        st.rerun()


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "hash":
        print(hash_password(sys.argv[2]))
    else:
        print('Cách dùng: python auth.py hash "mat-khau"')

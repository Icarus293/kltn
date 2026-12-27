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

# Phân quyền theo vai trò (RBAC), nguyên tắc QUYỀN TỐI THIỂU: mỗi vai trò ứng với một nhóm chức danh trong doanh
# nghiệp bán lẻ / F&B và chỉ thấy các trang phục vụ công việc đó.
# vai trò -> (tên hiển thị, chức danh / bộ phận, dùng dashboard để làm gì)
ROLES = {
    "admin":     ("Quản trị hệ thống", "Data Engineer (team Data, IT)",
                  "Vận hành hệ thống dữ liệu: mọi trang; DUY NHẤT được giám sát vận hành và quản lý tài khoản"),
    "lanh_dao":  ("Ban lãnh đạo", "Giám đốc, trưởng bộ phận",
                  "Ra quyết định: xem mọi trang phân tích; không xuất Excel (cần file thì yêu cầu DA)"),
    "da":        ("Phân tích dữ liệu (DA/BI)", "Data Analyst, BI Developer",
                  "Phân tích sâu, làm báo cáo: mọi trang phân tích, xuất Excel; độ mới của dữ liệu xem ở chuông thông "
                  "báo và khung lịch (chi tiết vận hành do DE nắm)"),
    "ba":        ("Phân tích nghiệp vụ (BA)", "Business Analyst",
                  "Chuyển câu hỏi nghiệp vụ thành yêu cầu phân tích: mọi trang phân tích, xuất Excel"),
    "dinh_gia":  ("Định giá & thu mua", "Pricing, Category Manager, Purchasing",
                  "Đặt giá bán, đàm phán nhập hàng: từng siêu thị, so sánh siêu thị, so giá cùng mặt hàng, khuyến mãi, "
                  "biến động giá"),
    "marketing": ("Marketing", "Trade / Digital Marketing",
                  "Lên chương trình khuyến mãi: từng siêu thị, khuyến mãi, biến động và nhịp độ giá, menu F&B"),
    "sales":     ("Kinh doanh (Sales)", "Sales, quản lý cửa hàng",
                  "Tra cứu giá đối thủ tại điểm bán: từng siêu thị, so giá cùng mặt hàng, khuyến mãi (chỉ xem)"),
    "tai_chinh": ("Tài chính – kế toán", "Kế toán quản trị, kiểm soát chi phí",
                  "Theo dõi mặt bằng giá, lạm phát giá đầu vào: so sánh siêu thị, so giá cùng mặt hàng, biến động giá"),
    "fnb":       ("Kinh doanh F&B", "Vận hành chuỗi F&B",
                  "Định giá món, combo của chuỗi F&B: tổng quan, menu F&B"),
    "viewer":    ("Khách (demo)", "Người xem thử",
                  "Xem thử: giới thiệu, tổng quan, từng siêu thị (chỉ xem)"),
}
ALL = set(ROLES)
# Nguyên tắc (team Data): tách nhiệm vụ – chỉ DE (admin) thấy vận hành và tài khoản; quyền tối thiểu theo công việc;
# quyền XEM tách khỏi quyền XUẤT (EXPORT_ROLES). Dữ liệu là giá công khai nên rủi ro chính là thông tin vận hành,
# tài khoản và xuất dữ liệu hàng loạt.
ANALYSTS = {"admin", "lanh_dao", "da", "ba"}          # xem mọi trang phân tích
# trang -> các vai trò được xem (khóa trang = tên tệp trong app_pages/)
PAGE_ROLES = {
    "gioi_thieu":    ALL,
    "tong_quan":     ALL,
    "thuong_hieu":   ANALYSTS | {"dinh_gia", "marketing", "sales", "viewer"},
    "so_sanh":       ANALYSTS | {"dinh_gia", "tai_chinh"},
    "cung_san_pham": ANALYSTS | {"dinh_gia", "sales", "tai_chinh"},
    "khuyen_mai":    ANALYSTS | {"dinh_gia", "marketing", "sales"},
    "bien_dong_gia": ANALYSTS | {"dinh_gia", "marketing", "tai_chinh"},
    "menu_fnb":      ANALYSTS | {"marketing", "fnb"},
    "hang_hoa":      ANALYSTS | {"dinh_gia", "marketing", "sales"},
    "het_hang":      ANALYSTS | {"dinh_gia", "sales"},          # thu mua: đứt hàng; cửa hàng: hàng đối thủ hết
    "chung_loai":    ANALYSTS | {"dinh_gia", "marketing"},      # danh mục hàng của đối thủ
    "quan_tam":      ANALYSTS | {"dinh_gia", "marketing"},
    "chat_luong":    {"admin"},
    "phan_quyen":    {"admin"},
}


def can_view(role: str, page: str) -> bool:
    return role in PAGE_ROLES.get(page, set())


# Xuất Excel: chỉ vai trò cần xử lý số liệu tiếp; Lãnh đạo (yêu cầu qua DA), Sales (đông người, tra cứu tại điểm bán)
# và Khách chỉ xem
EXPORT_ROLES = ALL - {"lanh_dao", "sales", "viewer"}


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

    _login_css()
    with st.container(key="lg_wrap"):
        left, right = st.columns([1.1, 1], gap="small")
        with left, st.container(key="lg_left"):
            st.html("""<div class='lgl'>
              <div class='brand'><img src='app/static/logos/vlu.png' alt=''><span>KHÓA LUẬN TỐT NGHIỆP<br>
                TRƯỜNG ĐẠI HỌC VĂN LANG</span></div>
              <div class='tag'>Hệ thống ELT phân tích<br><em>dữ liệu giá thương mại điện tử</em></div></div>""")
        with right, st.container(key="lg_card"):
            st.html("<h1 class='lg-h'>Đăng nhập</h1>")
            with st.form("login", border=False):
                name = st.text_input("Tên đăng nhập", autocomplete="username", placeholder="Nhập tên đăng nhập")
                pw = st.text_input("Mật khẩu", type="password", autocomplete="current-password",
                                   placeholder="Nhập mật khẩu")
                ok = st.form_submit_button("Đăng nhập", width="stretch")
            err = st.empty()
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
        err.error("Sai tên đăng nhập hoặc mật khẩu.", icon=":material/lock:")
    st.stop()


def _login_css() -> None:
    """Màn đăng nhập chia đôi: trái = ảnh lối đi siêu thị (Pexels) + khẩu hiệu lớn; phải = khối nâu đậm chứa biểu mẫu.
    Cỡ chữ: nhãn 13,5px, ô nhập 16px (không bị iOS phóng to), tiêu đề 32px; dưới 900px ẩn nửa trái."""
    import streamlit as st

    st.html("""<style>
[data-testid="stSidebar"],[data-testid="stSidebarCollapsedControl"],[data-testid="stExpandSidebarButton"],
[data-testid="stHeader"]{display:none!important}
.stApp{background:radial-gradient(120% 90% at 20% 10%,#F6EFE4,#E3D3BF)}
[data-testid="stMainBlockContainer"]{max-width:1160px!important;padding-top:6vh!important}
.st-key-lg_wrap [data-testid="stHorizontalBlock"]{gap:0!important;border-radius:30px;overflow:hidden;
  box-shadow:0 40px 90px rgba(60,35,20,.30);align-items:stretch}
.st-key-lg_wrap [data-testid="stColumn"]{display:flex}
.st-key-lg_left,.st-key-lg_card{width:100%;min-height:640px}
/* trái: ảnh lối đi siêu thị (Pexels) + lớp chuyển màu + khẩu hiệu lớn */
.st-key-lg_left{padding:0!important;background:#3A2418 url('app/static/login_aisle.jpg') center 30%/cover}
.lgl{position:relative;height:640px;overflow:hidden;
  background:linear-gradient(180deg,rgba(35,27,23,.55) 0%,rgba(35,27,23,0) 26%,rgba(35,27,23,.15) 48%,rgba(35,27,23,.92) 100%)}
.lgl .brand{position:absolute;left:36px;top:32px;display:flex;align-items:center;gap:10px}
.lgl .brand img{height:42px;filter:drop-shadow(0 2px 6px rgba(0,0,0,.3))}
.lgl .brand span{font-size:11.5px;font-weight:700;letter-spacing:.12em;color:#FFF3E6;line-height:1.45}
.lgl .tag{position:absolute;left:36px;right:36px;bottom:44px;font-size:38px;font-weight:800;line-height:1.15;
  letter-spacing:-.02em;color:#FFF8F0;text-wrap:balance}
.lgl .tag em{font-style:normal;color:#FF8A70}
/* phải: khối nâu đậm chứa biểu mẫu */
.st-key-lg_card{background:#231B17;padding:64px 56px 40px!important;justify-content:center;gap:4px}
.lg-h{font-size:32px!important;font-weight:700!important;color:#F6EFE4!important;margin:0 0 22px!important;padding:0!important;
  letter-spacing:-.02em;text-align:center}
.st-key-lg_card [data-testid="stForm"]{padding:0;border:none}
.st-key-lg_card [data-testid="stWidgetLabel"] p{font-size:13.5px!important;font-weight:500;color:#CDBFB1!important}
.st-key-lg_card [data-testid="stTextInputRootElement"],.st-key-lg_card [data-baseweb="input"]{border-radius:12px!important;
  background:transparent!important;border:1px solid #5B4A3F!important;height:50px!important;min-height:50px}
.st-key-lg_card [data-testid="stTextInputRootElement"] *{background:transparent!important}
.st-key-lg_card input{font-size:16px!important;color:#F6EFE4!important;-webkit-text-fill-color:#F6EFE4;height:48px!important;
  caret-color:#F6EFE4}
.st-key-lg_card input::placeholder{color:#7D6C60!important;-webkit-text-fill-color:#7D6C60}
.st-key-lg_card input:-webkit-autofill{-webkit-box-shadow:0 0 0 40px #231B17 inset!important}
.st-key-lg_card [data-testid="stTextInputRootElement"]:focus-within{border-color:#E0A27A!important;
  box-shadow:0 0 0 3px rgba(224,162,122,.18)}
.st-key-lg_card [data-testid="stTextInputRootElement"] button{color:#B8A898!important}
.st-key-lg_card [data-testid="stFormSubmitButton"] button{border-radius:12px;min-height:52px;background:#D82231;color:#fff;
  border:none;margin-top:14px;transition:background .2s,transform .2s}
.st-key-lg_card [data-testid="stFormSubmitButton"] button p{font-size:16px!important;font-weight:600}
.st-key-lg_card [data-testid="stFormSubmitButton"] button:hover{background:#B81B29;transform:translateY(-1px)}
[data-testid="InputInstructions"]{display:none!important}
@media (max-width:900px){.st-key-lg_left{display:none}.st-key-lg_card{min-height:auto}}
</style>""")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "hash":
        print(hash_password(sys.argv[2]))
    else:
        print('Cách dùng: python auth.py hash "mat-khau"')

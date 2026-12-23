"""Bộ quy tắc giao diện (design system) của dashboard – MỌI trang chỉ dùng các hằng số và thành phần ở đây.

1. Màu – mỗi màu một nghĩa, không dùng lẫn:
   - Khung giao diện (sáng): nền kem #F6EFE4, thẻ trắng ngà #FFFCF7, chữ nâu đen #2B2420, đường kẻ #E8DDCC.
     Đỏ Văn Lang #D82231 CHỈ dùng cho nhận diện (logo, mục menu đang chọn, nút chính, dòng nhãn nhỏ đầu trang).
   - Thương hiệu: màu lấy từ chính logo (SITE_COLORS) – chỉ dùng trong biểu đồ và dải màu mảnh; không tô nền chữ.
   - Biến động giá (góc nhìn người mua): giảm giá / rẻ hơn = xanh thép #3A7CA5, tăng giá / đắt hơn = cam đất #E07A3F
     – cặp bổ túc lạnh / nóng, hài hòa trên nền kem, người mù màu vẫn phân biệt; luôn kèm mũi tên ▲▼ và chữ.
   - Trạng thái vận hành: xanh lá = bình thường, hổ phách = cảnh báo, đỏ = lỗi (chỉ ở trang Giám sát vận hành).
   - Mức độ (bản đồ nhiệt, bậc giảm giá): một sắc xanh lam, kem nhạt -> xanh đậm.
2. Chữ: Be Vietnam Pro. Tiêu đề trang 26/800 · tiêu đề mục 18/700 · tiêu đề thẻ 15/700 · nội dung 14 · chú thích 12,5.
   Số liệu: lớn 26/700, vừa 18/700. Tiêu đề thẻ là KẾT LUẬN (câu có số), dòng phụ nói cách đọc.
3. Hình khối: bo góc 12px (thẻ) / 8px (nhãn, ảnh nhỏ); khoảng cách bội số 8px; viền 1px, không đổ bóng, không gradient.
4. Từ ngữ: "sản phẩm" (siêu thị), "món" (F&B), "dòng" chỉ dùng cho dữ liệu thô ở trang vận hành; "trung vị" (không
   viết "giá giữa"), "trung bình" (không viết "TB"); so sánh dùng "chênh lệch", không dùng "thắng / thua". Tên bảng,
   tên DAG chỉ xuất hiện ở trang Giám sát vận hành.
5. Hai giao diện: sáng (mặc định) và tối "neon tiết chế" (người dùng chọn ở nút sáng/tối thanh trên hoặc Cài đặt ở thanh bên). Mọi màu khung
   giao diện là token: HTML/CSS dùng var(--ink)…, biểu đồ dùng T("ink")…; màu website / tăng-giảm có bản sáng hơn
   cho nền tối. Không đổ bóng, không phát sáng ở cả hai giao diện.
6. Logo: static/logos/marks/<site>.png – biểu tượng vuông 256px chuẩn hóa bằng static/logos/build_logos.py;
   "logo chữ" = brand_lockup() (biểu tượng + tên). Ảnh sản phẩm: link công khai của website (dim_product_image).
"""

import html as _html

import pandas as pd
import streamlit as st

SUPERMARKETS = ["Bách Hóa Xanh", "Lotte Mart", "Co.op Online", "Kingfoodmart", "Siêu thị GO!"]
FNB = ["Lotteria", "Domino's Pizza", "The Coffee House"]
SITES = SUPERMARKETS + FNB
SITE_CODE = {"Bách Hóa Xanh": "bachhoaxanh", "Lotte Mart": "lottemart", "Co.op Online": "cooponline",
             "Kingfoodmart": "kingfoodmart", "Siêu thị GO!": "sieuthigo", "Lotteria": "lotteria",
             "Domino's Pizza": "dominos", "The Coffee House": "thecoffeehouse"}
SITE_NAME = {v: k for k, v in SITE_CODE.items()}
# màu lấy từ logo (đếm màu chủ đạo của tệp logo gốc)
SITE_COLORS = {"Bách Hóa Xanh": "#00793F", "Lotte Mart": "#A82418", "Co.op Online": "#0B1EA0",
               "Kingfoodmart": "#F07A14", "Siêu thị GO!": "#E30613", "Lotteria": "#E0002F",
               "Domino's Pizza": "#0078AE", "The Coffee House": "#F57523"}
SITE_TAGLINE = {"Bách Hóa Xanh": "Chuỗi bách hóa của Thế Giới Di Động · giá mặc định của web",
                "Lotte Mart": "Đại siêu thị Hàn Quốc · giá theo kho Nam Sài Gòn",
                "Co.op Online": "Kênh trực tuyến của Saigon Co.op · giá mặc định của web",
                "Kingfoodmart": "Siêu thị thực phẩm cao cấp · giá mặc định của web",
                "Siêu thị GO!": "Đại siêu thị Central Retail · giá tại GO! An Lạc",
                "Lotteria": "Chuỗi gà rán và burger", "Domino's Pizza": "Chuỗi pizza giao tận nơi",
                "The Coffee House": "Chuỗi cà phê và trà"}
SITE_ICONS = {"Bách Hóa Xanh": ":material/storefront:", "Lotte Mart": ":material/local_mall:",
              "Co.op Online": ":material/shopping_cart:", "Kingfoodmart": ":material/workspace_premium:",
              "Siêu thị GO!": ":material/store:", "The Coffee House": ":material/local_cafe:",
              "Lotteria": ":material/lunch_dining:", "Domino's Pizza": ":material/local_pizza:"}

SITE_COLORS_DARK = {"Bách Hóa Xanh": "#34B56F", "Lotte Mart": "#E0604E", "Co.op Online": "#6E7DF5",
                    "Kingfoodmart": "#F79A45", "Siêu thị GO!": "#FF5A5F", "Lotteria": "#FF5C85",
                    "Domino's Pizza": "#38AEE6", "The Coffee House": "#FF9A5C"}
_TOKENS = {
    "light": dict(ink="#2B2420", text="#3A322C", muted="#6B6056", subtle="#776C61", faint="#B3A898", line="#E8DDCC",
                  line2="#F3ECE1", card="#FFFCF7", canvas="#F6EFE4", accent="#D82231", hl="#EAF2F7", on_high="#FFFFFF",
                  down="#3A7CA5", up="#E07A3F", sbg="#FBF6EE", imbg="#FFFFFF"),
    "dark": dict(ink="#F5F3FF", text="#E6E3F5", muted="#B9B3D6", subtle="#938DB3", faint="#6F6990", line="#2E2948",
                 line2="#231F38", card="#17142A", canvas="#0F0D1A", accent="#FF4FA3", hl="#16283A", on_high="#0F0D1A",
                 down="#7FB8DA", up="#F4A26B", sbg="#0B0914", imbg="#DCD5CA"),
}
# Nhóm món của chuỗi F&B: website ghi tiếng Anh / viết hoa -> tên tiếng Việt viết thường (tên đồ uống quen thuộc
# như Americano, Espresso, Matcha giữ nguyên). Dùng ở trang Menu F&B và trang Giới thiệu.
MENU_GROUP_VI = {
    "BEST SELLER": "Bán chạy", "PROMOTION": "Khuyến mãi", "BURGER": "Burger", "COMBO BURGER": "Combo burger",
    "CHICKEN": "Gà rán", "CHICKEN SET": "Combo gà", "DESSERT": "Tráng miệng", "DRINK": "Đồ uống",
    "RICE & SPAGHETTI": "Cơm & mì Ý", "Appetizer": "Khai vị", "Chicken": "Gà", "Dessert": "Tráng miệng",
    "Drinks": "Đồ uống", "Pasta": "Mì Ý", "Pizza": "Pizza", "Bánh Mặn": "Bánh mặn", "Bánh Ngọt": "Bánh ngọt",
    "Cà Phê Phin": "Cà phê phin", "Trà Sữa": "Trà sữa", "Trà Trái Cây": "Trà trái cây",
    "Pizza & Pasta": "Pizza & mì Ý",
}


def menu_group(x):
    """Tên nhóm món tiếng Việt (chuỗi hoặc pandas Series); nhóm chưa có trong bảng giữ nguyên."""
    if isinstance(x, pd.Series):
        return x.map(lambda v: MENU_GROUP_VI.get(v, v))
    return MENU_GROUP_VI.get(x, x)
_SEQ = {"light": ["#F2EEE6", "#C9DCE5", "#8DB8CC", "#4E8CAB", "#235F7D"],      # kem -> xanh lam đậm
        "dark": ["#1E2235", "#24405A", "#2F6385", "#4E8CB3", "#9CC8E2"]}
# Hằng số cho HTML (đổi theo giao diện nhờ biến CSS); biểu đồ (vẽ trên canvas) dùng T("…")
INK, TEXT, MUTED, SUBTLE, LINE, CANVAS = (f"var(--{k})" for k in ("ink", "text", "muted", "subtle", "line", "canvas"))
VLU_RED = "#D82231"
VLU_LOGO = "app/static/logos/vlu.png"
STATUS = {"ok": "#16A34A", "warn": "#D97706", "error": "#DC2626"}
FIT_MIN = 0.6         # mức thu nhỏ thấp nhất khi mở thanh bên / lịch (hẹp hơn nữa thì để xếp lại) – xem inject_css()


def mode() -> str:
    """"light" | "dark" theo lựa chọn của người dùng (menu ⋮ > Settings); Streamlit chạy lại trang khi đổi."""
    try:
        return "dark" if st.context.theme.type == "dark" else "light"
    except Exception:
        return "light"


def T(key: str) -> str:
    """Màu token theo giao diện hiện tại – dùng trong biểu đồ ECharts (không đọc được biến CSS)."""
    return _TOKENS[mode()][key]


class _Price(dict):   # noqa: D101
    def __getitem__(self, k):
        return T(k)


PRICE = _Price()                     # PRICE["down"] / PRICE["up"]: giảm (rẻ hơn) / tăng (đắt hơn) giá


def logo_url(site: str) -> str:
    return f"app/static/logos/marks/{SITE_CODE.get(site, site)}.png"


def esc(x) -> str:
    return _html.escape("" if x is None or (isinstance(x, float) and pd.isna(x)) else str(x))


def site_color(site: str) -> str:
    return (SITE_COLORS_DARK if mode() == "dark" else SITE_COLORS).get(site, T("subtle"))


# Mã hóa phụ (ngoài màu) cho các thương hiệu cùng tông: GO! (đỏ, gần Lotte / Lotteria), 3 chuỗi F&B (gần màu siêu
# thị) -> họa tiết trên cột, nét đứt trên đường. Chú giải ECharts tự hiện họa tiết tương ứng.
_DECAL = {"Siêu thị GO!": {"symbol": "rect", "dashArrayX": [1, 0], "dashArrayY": [3, 4], "rotation": 0.7854,
                           "color": "rgba(255,255,255,0.55)"},
          "Lotteria": {"symbol": "circle", "symbolSize": 0.8, "dashArrayX": 5, "dashArrayY": 5,
                       "color": "rgba(255,255,255,0.6)"},
          "Domino's Pizza": {"symbol": "circle", "symbolSize": 0.8, "dashArrayX": 5, "dashArrayY": 5,
                             "color": "rgba(255,255,255,0.6)"},
          "The Coffee House": {"symbol": "rect", "dashArrayX": [1, 0], "dashArrayY": [3, 4], "rotation": -0.7854,
                               "color": "rgba(255,255,255,0.55)"}}


def site_style(site: str, **extra) -> dict:
    """itemStyle cho cột / miếng của một website: màu thương hiệu + họa tiết (nếu có)."""
    st_ = {"color": site_color(site), **extra}
    if site in _DECAL:
        st_["decal"] = _DECAL[site]
    return st_


def site_line(site: str, width: float = 2) -> dict:
    """lineStyle cho đường của một website: GO! và chuỗi F&B dùng nét đứt."""
    return {"width": width, "color": site_color(site), **({"type": "dashed"} if site in _DECAL else {})}


def status_color(kind: str) -> str:
    return PRICE[kind]


def diverging_colors() -> list[str]:
    """Rẻ hơn (xanh cổ vịt) -> ngang mặt bằng (xám) -> đắt hơn (tím)."""
    mid = T("line2")
    return [T("down"), tint(T("down"), 0.45), mid, tint(T("up"), 0.45), T("up")]


def ordinal_colors() -> list[str]:
    return _SEQ[mode()][1:]


def sequential_colors() -> list[str]:
    return _SEQ[mode()]


def tint(hex_color: str, amount: float) -> str:
    """Pha màu với nền thẻ (amount 0 = nền thẻ, 1 = màu gốc) – thang một sắc độ, đúng cho cả giao diện sáng và tối."""
    h, b0 = hex_color.lstrip("#"), T("card").lstrip("#")
    c1 = [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    c0 = [int(b0[i:i + 2], 16) for i in (0, 2, 4)]
    return "#%02X%02X%02X" % tuple(round(a + (c - a) * amount) for a, c in zip(c0, c1))


# ------------------------------------------------------------------ CSS chung (một lần mỗi lượt chạy trang)
_CSS = """
<style>
.stApp [data-testid="stMainBlockContainer"]{max-width:1320px}
[class*="st-key-card"]{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px 20px 14px}
.ds-eyebrow{font-size:12px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:var(--accent);margin:0}
.ds-meta{display:flex;flex-wrap:wrap;gap:8px;margin:2px 0 4px}
.ds-chip{display:inline-flex;align-items:center;gap:6px;padding:3px 10px;border-radius:8px;background:var(--card);
  border:1px solid var(--line);font-size:12.5px;color:var(--muted)}
.ds-chip b{color:var(--ink);font-weight:600}
.ds-sec{display:flex;align-items:baseline;gap:12px;margin:22px 0 10px;padding-bottom:8px;border-bottom:1px solid var(--line)}
.ds-sec .n{font-size:13px;font-weight:700;color:var(--faint);font-variant-numeric:tabular-nums}
.ds-sec .t{font-size:18px;font-weight:700;color:var(--ink)}
.ds-sec .d{font-size:13px;color:var(--subtle);margin-left:auto;text-align:right}
.ds-h{font-size:15px;font-weight:700;color:var(--ink);line-height:1.35;margin:0}
.ds-sub{font-size:12.5px;color:var(--subtle);margin:2px 0 8px;line-height:1.45}
.ds-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin:4px 0 8px}
.ds-kpi{position:relative;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px 12px;min-height:96px;
  transition:transform .25s cubic-bezier(.22,1,.36,1),box-shadow .25s,border-color .25s;cursor:default}
.ds-kpi:hover{transform:translateY(-4px) scale(1.035);box-shadow:0 14px 30px rgba(60,30,15,.13);border-color:var(--faint);z-index:2}
.ds-kpi .v,.ds-kpi .sp{transition:transform .3s cubic-bezier(.22,1,.36,1)}
.ds-kpi:hover .v{transform:scale(1.08);transform-origin:left center}
.ds-kpi:hover .sp{transform:scale(1.7);transform-origin:right bottom}
.st-key-fstrip{background:#FFF4E5;border:1px solid #F3D3A6;border-radius:12px;padding:6px 8px 6px 14px;margin:0 0 6px}
.ds-fs{font-size:13.5px;color:#7A4B12;display:flex;align-items:center;gap:8px}
.ds-fs b{color:#5C3608}
.ds-fs .dot{width:8px;height:8px;border-radius:50%;background:#D97706;flex:none}
/* đang tải: thanh tiến trình mảnh chạy ở mép trên (thay cho màn hình đứng yên) */
.stApp[data-test-script-state="running"]:before{content:'';position:fixed;top:0;left:0;height:3px;width:35%;z-index:1000000;
  background:linear-gradient(90deg,transparent,var(--accent),#F07A14);animation:dsLoad 1.1s ease-in-out infinite}
@keyframes dsLoad{0%{transform:translateX(-100%)}100%{transform:translateX(300%)}}
/* màn hình hẹp (máy chiếu 1280px, laptop nhỏ): lưới tự xếp lại */
@media (max-width:1366px){.ds-ph h1{font-size:26px}.ds-kpi .v{font-size:22px}.ds-cards{grid-template-columns:repeat(auto-fill,minmax(150px,1fr))}}
/* thẻ bấm được cả khối (link_card) */
[class*="st-key-lc_"]{position:relative;transition:transform .25s cubic-bezier(.22,1,.36,1),box-shadow .25s}
[class*="st-key-lc_"]:has([data-testid="stPageLink"]):hover{transform:translateY(-4px);z-index:2}
[class*="st-key-lc_"] [data-testid="stElementContainer"]:has([data-testid="stPageLink"]){position:absolute!important;
  inset:0;z-index:3;margin:0!important;width:100%!important;height:100%}
[class*="st-key-lc_"] [data-testid="stPageLink"],[class*="st-key-lc_"] [data-testid="stPageLink"] a{width:100%!important;
  height:100%!important;max-width:none!important;opacity:0}
[class*="st-key-lc_"] [data-testid="stPageLink"] a:focus-visible{opacity:1;background:transparent;outline:2px solid var(--accent)}
/* đầu trang */
.ds-ph{position:relative;overflow:hidden;background:linear-gradient(115deg,var(--card) 35%,var(--canvas));
  border:1px solid var(--line);border-radius:20px;padding:22px 28px 18px;margin:0 0 8px}
.ds-ph h1{font-size:30px;font-weight:800;color:var(--ink);margin:4px 0 2px;letter-spacing:-.02em;line-height:1.2;padding:0}
.ds-ph .ds-pd{font-size:14.5px;color:var(--muted);margin:2px 0 12px;max-width:820px;line-height:1.55;position:relative}
.ds-ph .ds-meta{position:relative}
.ds-ph i{position:absolute;border-radius:50%;pointer-events:none}
.ds-ph .r1{width:300px;height:300px;right:-70px;top:-150px;border:34px solid var(--accent);opacity:.07}
.ds-ph .r2{width:170px;height:170px;right:150px;bottom:-120px;border:22px solid #F07A14;opacity:.08}
.ds-chip{transition:transform .2s,box-shadow .2s,border-color .2s}
.ds-chip:hover{transform:translateY(-2px);box-shadow:0 6px 14px rgba(60,30,15,.1);border-color:var(--faint)}
.ds-chip .lv{width:7px;height:7px;border-radius:50%;background:#2E9E5B;box-shadow:0 0 0 0 rgba(46,158,91,.5);
  animation:dsPulse 2s infinite}
@keyframes dsPulse{0%{box-shadow:0 0 0 0 rgba(46,158,91,.45)}70%{box-shadow:0 0 0 7px rgba(46,158,91,0)}100%{box-shadow:0 0 0 0 rgba(46,158,91,0)}}
.ds-kpi .l{font-size:12.5px;color:var(--muted);font-weight:500}
.ds-kpi .v{font-size:26px;font-weight:700;color:var(--ink);line-height:1.2;margin-top:4px;font-variant-numeric:tabular-nums}
.ds-kpi .s{font-size:12px;color:var(--subtle);margin-top:2px;padding-right:96px}
.ds-kpi .sp{position:absolute;right:14px;bottom:12px}
.ds-up{color:var(--up);font-weight:600}.ds-down{color:var(--down);font-weight:600}
.ds-mark{border-radius:22%;object-fit:contain;flex:none;box-shadow:0 0 0 1px var(--line)}
.ds-lock{display:inline-flex;align-items:center;gap:10px}
.ds-lock .nm{font-weight:700;color:var(--ink);line-height:1.2}
.ds-lock .sb{font-size:12px;color:var(--subtle);font-weight:400}
.ds-cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(176px,1fr));gap:12px}
.ds-card{position:relative;display:flex;flex-direction:column;background:var(--card);border:1px solid var(--line);border-radius:12px;
  overflow:hidden;text-decoration:none!important;color:inherit!important;transition:border-color .15s}
.ds-card:hover{border-color:var(--faint)}
.ds-card .im{height:148px;display:flex;align-items:center;justify-content:center;border-bottom:1px solid var(--line2)}
.ds-card .im img{max-height:132px;max-width:88%;object-fit:contain}
.ds-card .im .na{font-size:12px;color:#A1A1AA;text-align:center;padding:0 12px}
.ds-card .bd{padding:10px 12px 12px;display:flex;flex-direction:column;gap:4px;flex:1}
.ds-card .nm{font-size:13px;font-weight:500;color:var(--text);line-height:1.38;display:-webkit-box;-webkit-line-clamp:2;
  -webkit-box-orient:vertical;overflow:hidden;min-height:36px}
.ds-card .pr{font-size:16px;font-weight:700;color:var(--ink);font-variant-numeric:tabular-nums}
.ds-card .old{font-size:12px;color:var(--faint);text-decoration:line-through;margin-left:6px;font-weight:400}
.ds-card .bg{position:absolute;top:10px;left:10px;background:var(--accent);color:#fff;font-weight:700;font-size:12px;
  padding:2px 7px;border-radius:6px}
.ds-card .ft{display:flex;align-items:center;gap:6px;font-size:11.5px;color:var(--subtle);margin-top:auto;padding-top:4px}
.ds-card .ft img{width:16px;height:16px;border-radius:4px}
.ds-dot{width:8px;height:8px;border-radius:50%;display:inline-block;flex:none}
.ds-stripe{height:4px;border-radius:12px 12px 0 0;margin:-18px -20px 16px}

/* ---- thanh bên: chữ lớn hơn, mục đang mở có vạch màu ---- */
[data-testid="stNavSectionHeader"]{font-size:11.5px!important;font-weight:700!important;letter-spacing:.1em;
  text-transform:uppercase;color:var(--subtle)!important;margin-top:10px}
[data-testid="stSidebarNavLink"]{min-height:40px;border-radius:10px;padding:0 10px;transition:background .15s,transform .15s}
[data-testid="stSidebarNavLink"] p{font-size:15px!important}
[data-testid="stSidebarNavLink"] [data-testid="stIconMaterial"]{font-size:21px!important}
[data-testid="stSidebarNavLink"]:hover{transform:translateX(2px)}
[data-testid="stSidebarNavLink"][aria-current="page"]{box-shadow:inset 3px 0 0 var(--accent)}
[data-testid="stSidebarNavLink"][aria-current="page"] p{font-weight:700}
.acct{display:flex;align-items:center;gap:10px;min-width:0}
.acct .av{width:38px;height:38px;flex:none;border-radius:50%;background:var(--accent);color:#fff;font-weight:700;
  font-size:14px;display:flex;align-items:center;justify-content:center}
.acct b{display:block;font-size:14.5px;color:var(--ink);line-height:1.25}
.acct small{display:block;font-size:12.5px;color:var(--subtle);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.st-key-acct{align-items:center;flex-wrap:nowrap!important}
.st-key-acct>div:first-child{flex:1 1 auto!important;min-width:0!important;width:auto!important}
.st-key-acct button{border-radius:10px;padding:4px 10px;min-height:36px}

/* ---- thanh bên THU GỌN: thành dải icon 92px (vẫn bấm được), rê chuột hiện tên trang ---- */
.stApp:has([data-testid="stExpandSidebarButton"]) section[data-testid="stSidebar"]{transform:none!important;
  width:92px!important;min-width:92px!important;max-width:92px!important;overflow:visible!important}
.stApp:has([data-testid="stExpandSidebarButton"]) [data-testid="stSidebarContent"]{overflow:visible!important}
.stApp:has([data-testid="stExpandSidebarButton"]) [data-testid="stSidebarUserContent"],
.stApp:has([data-testid="stExpandSidebarButton"]) [data-testid="stNavSectionHeader"],
.stApp:has([data-testid="stExpandSidebarButton"]) [data-testid="stSidebarNavSeparator"]{display:none!important}
.stApp:has([data-testid="stExpandSidebarButton"]) [data-testid="stSidebarNav"]{padding-top:64px}
.stApp:has([data-testid="stExpandSidebarButton"]) [data-testid="stSidebarNavItems"]{padding:0 10px}
.stApp:has([data-testid="stExpandSidebarButton"]) [data-testid="stSidebarNavLink"]{justify-content:center;padding:0;
  position:relative;width:46px;min-height:44px;margin:2px auto}
.stApp:has([data-testid="stExpandSidebarButton"]) [data-testid="stSidebarNavLink"] span[label]{display:none;position:absolute;
  left:54px;top:50%;transform:translateY(-50%);background:var(--ink);border-radius:8px;padding:5px 10px;
  white-space:nowrap;z-index:1000;box-shadow:0 6px 16px rgba(0,0,0,.18)}
.stApp:has([data-testid="stExpandSidebarButton"]) [data-testid="stSidebarNavLink"] span[label] p{color:var(--canvas)!important;font-size:13px!important}
.stApp:has([data-testid="stExpandSidebarButton"]) [data-testid="stSidebarNavLink"]:hover span[label]{display:block}
.stApp:has([data-testid="stExpandSidebarButton"]) [data-testid="stSidebarNavLink"][aria-current="page"]{box-shadow:none;
  background:var(--accent)!important}
.stApp:has([data-testid="stExpandSidebarButton"]) [data-testid="stSidebarNavLink"][aria-current="page"] [data-testid="stIconMaterial"]{color:#fff!important}

[data-testid="stElementContainer"]:has(.ds-js){display:none}
/* ---- tiêu đề thẻ + nhãn "Bấm để lọc" (thay cho câu gợi ý lặp lại ở từng dòng phụ) ---- */
.ds-ht{display:flex;align-items:flex-start;gap:10px}.ds-ht .ds-h{flex:1;min-width:0}
.ds-click{flex:none;display:inline-flex;align-items:center;gap:4px;font-size:11.5px;font-weight:600;color:var(--subtle);
  border:1px dashed var(--faint);border-radius:999px;padding:2px 10px 2px 7px;white-space:nowrap;margin-top:1px}
.ds-click i{font-family:'Material Symbols Rounded';font-style:normal;font-weight:400;font-size:15px;line-height:1}
/* ---- chip "Đang lọc theo biểu đồ" của drill-down: bấm chip (✕) = bỏ chọn ---- */
[class*="st-key-dchip_"]{gap:8px!important;margin:2px 0 10px;flex-wrap:wrap!important}
.ds-dl{font-size:13px;font-weight:600;color:var(--subtle);white-space:nowrap}
[class*="st-key-dchip_"] button[kind="secondary"]{border-radius:999px;min-height:30px;padding:2px 10px 2px 14px;
  background:var(--hl);border:1px solid var(--down);color:var(--ink)}
[class*="st-key-dchip_"] button[kind="secondary"]:hover{border-color:var(--accent);color:var(--accent)}
[class*="st-key-dchip_"] button p{font-size:13px!important;font-weight:600}
/* ---- khung chờ: khối biểu đồ chưa vẽ xong có nền nhấp nháy nhẹ thay vì ô trống ---- */
[data-testid="stEChartsChart"]:not(:has(canvas,svg)){border-radius:10px;background:linear-gradient(90deg,var(--line2) 25%,
  var(--canvas) 50%,var(--line2) 75%);background-size:200% 100%;animation:dsSk 1.3s linear infinite}
@keyframes dsSk{0%{background-position:200% 0}100%{background-position:-200% 0}}
/* ---- tab (Biến động, So sánh, So giá): chữ lớn hơn, tab đang mở đậm ---- */
[data-testid="stTabs"] button[role="tab"] p{font-size:15px!important}
[data-testid="stTabs"] button[role="tab"][aria-selected="true"] p{font-weight:700;color:var(--ink)}
/* ---- ảnh sản phẩm: nền ảnh theo giao diện (tối: kem dịu, nền trắng của ảnh hòa vào nhờ multiply) ---- */
.ds-card .im,.gd .im{background:var(--imbg)!important}
.ds-card .im img,.gd .im img{mix-blend-mode:multiply}
/* ---- bàn phím: viền nổi khi di chuyển bằng phím Tab ---- */
.stApp button:focus-visible,.stApp a:focus-visible,.stApp [role="tab"]:focus-visible,.stApp input:focus-visible,
.stApp [role="option"]:focus-visible{outline:2px solid var(--accent)!important;outline-offset:2px}
/* ---- lọc siêu thị ở thanh bên: chip logo + tên ngắn ---- */
[data-testid="stSidebar"] [data-testid="stButtonGroup"] img{width:18px;height:18px;border-radius:5px;
  vertical-align:-4px;margin-right:2px}
[data-testid="stSidebar"] [data-testid="stButtonGroup"] button{min-height:32px;padding:2px 10px}
</style>
"""


def inject_css() -> None:
    tok = _TOKENS[mode()]
    st.html("<style>:root{" + ";".join(f"--{k}:{v}" for k, v in tok.items()) + "}"
            + ("[data-testid='stSidebarNav'] a[aria-current='page'] span{color:#FF4FA3!important}" if mode() == "dark"
               else "") + "</style>" + _CSS)
    # Định dạng số kiểu Việt Nam trong biểu đồ: formatter "localized" / "percent" / "compact" của st.echarts_chart
    # dùng Intl.NumberFormat theo navigator.languages -> đặt ngôn ngữ ưu tiên vi-VN (1.200 · 22,6%) bất kể trình
    # duyệt cài tiếng gì. (DOMPurify: script phải nằm trong thẻ gốc.)
    # Thu nhỏ thay vì bóp: khi thanh bên / lịch mở làm phần giữa hẹp lại, giữ bố cục chuẩn
    # rồi thu nhỏ đều (CSS zoom) cho vừa – chữ, thẻ, biểu đồ không xuống hàng / méo. Thu nhỏ tối đa tới FIT_MIN; hẹp
    # hơn nữa thì để Streamlit tự xếp lại như cũ. (Script không dùng toán tử "<" vì DOMPurify.)
    # Chuẩn = bố cục khi thanh bên thu gọn (dải icon 92px) và lịch thu gọn (64px): phần giữa luôn được dựng ở độ rộng
    # chuẩn D đó; mở thanh bên / lịch -> chỉ thu nhỏ (zoom = chỗ còn lại / D), vị trí mọi thứ giữ nguyên.
    fit = ("(function(){var M=%s;function fit(){var c=document.querySelector('[data-testid=stMainBlockContainer]');"
           "if(!c)return;var p=c.parentElement,cs=getComputedStyle(p);"
           "var a=p.clientWidth-parseFloat(cs.paddingLeft)-parseFloat(cs.paddingRight);"
           "var sb=document.querySelector('[data-testid=stSidebar]');"
           "var sw=sb?sb.getBoundingClientRect().width:0;var pr=parseFloat(cs.paddingRight)||0;"
           "var ref=a+Math.max(0,sw-92)+Math.max(0,pr-64);"
           # max-width gốc đo một lần; KHÔNG gỡ zoom mỗi lượt (gỡ ra là bảng st.dataframe đo lại ở độ rộng hẹp
           # rồi kẹt ở đó) – chỉ đổi style khi giá trị thật sự khác
           "if(window.__dsMW===undefined||!c.style.zoom){var oz=c.style.zoom;if(!oz)"
           "window.__dsMW=parseFloat(getComputedStyle(c).maxWidth);}"
           "var mw=window.__dsMW;var D=Math.min(isNaN(mw)?ref:mw,ref);var z=a/D;"
           "var pn=document.querySelector('.st-key-rpanel,.st-key-rpanel_min');"   # lịch khung phải giữ cỡ gốc
           # bảng st.dataframe (glide grid) tự đo độ rộng theo pixel màn hình rồi bị zoom thêm lần nữa -> chỉ còn z
           # chiều rộng; bù zoom 1/z cho khung bảng (như lịch khung phải) để bảng phủ đúng thẻ
           "var zz=(z>=0.995||M>z)?'':String(1/z);"
           "document.querySelectorAll('[data-testid=stDataFrame]').forEach(function(t){var f=t.parentElement;"
           "if(f&&f.style.zoom!=zz)f.style.zoom=zz;});"
           "if(z>=0.995||M>z){if(c.style.zoom){c.style.zoom='';c.style.width='';c.style.maxWidth='';}"
           "if(pn)pn.style.zoom='';}"
           "else{if(Math.abs((parseFloat(c.style.zoom)||1)-z)>0.002||c.style.width!=D+'px'){"
           "c.style.zoom=z;c.style.width=D+'px';c.style.maxWidth=D+'px';}if(pn)pn.style.zoom=1/z;}}"
           "fit();if(!window.__dsFit){window.__dsFit=new ResizeObserver(function(){fit()});"
           "var m=document.querySelector('[data-testid=stMain]');if(m)window.__dsFit.observe(m);"
           "var s=document.querySelector('[data-testid=stSidebar]');if(s)window.__dsFit.observe(s);"
           "window.__dsFitTimer=setInterval(fit,700);}})();") % FIT_MIN
    st.html("<div class='ds-js' style='display:none'><script>try{Object.defineProperty(Navigator.prototype,'languages',"
            "{get:function(){return ['vi-VN','vi']},configurable:true})}catch(e){}" + fit + "</script></div>",
            unsafe_allow_javascript=True)


# ------------------------------------------------------------------ khung trang / thẻ
def updated_at() -> pd.Timestamp:
    from data import exported_at

    t = pd.Timestamp(exported_at())
    return t.tz_convert("Asia/Ho_Chi_Minh") if t.tzinfo else t


PAGE_DESC = {
    "Tổng quan thị trường": "Quy mô danh mục, tỉ lệ khuyến mãi và cơ cấu nhóm hàng của 5 siêu thị.",
    "Phân tích từng siêu thị": "Hồ sơ một siêu thị: quy mô, vị thế giá, khuyến mãi, nhịp độ đổi giá.",
    "So sánh siêu thị": "Đơn giá chuẩn và khuyến mãi theo nhóm hàng; so sánh cặp siêu thị.",
    "So giá cùng mặt hàng": "Giá cùng một sản phẩm (thương hiệu, loại, quy cách) giữa các siêu thị.",
    "Khuyến mãi": "Quy mô, phân bố mức giảm và sản phẩm có mức giảm cao nhất.",
    "Biến động & nhịp độ giá": "Biến động giá theo ngày, tần suất đổi giá và chu kỳ khuyến mãi.",
    "Menu chuỗi F&B": "Thực đơn, combo và phân bố giá của Lotteria, Domino's Pizza, The Coffee House.",
    "Tổng quan hàng hóa": "Tín hiệu phi giá: tồn kho, biến động danh mục, lượt xem.",
    "Tình trạng hết hàng": "Tỉ lệ đứt hàng tại điểm bán cố định (Co.op, Kingfood, Lotte) và nguồn cung thay thế.",
    "Sản phẩm mới & ngừng bán": "Biến động danh mục: sản phẩm mới và ngừng bán.",
    "Mức độ quan tâm": "Lượt xem/ngày của sản phẩm Lotte Mart – chỉ báo nhu cầu.",
    "Giám sát vận hành": "Trạng thái thu thập, khối lượng dữ liệu và kiểm thử chất lượng pipeline.",
    "Tài khoản & phân quyền": "Vai trò, quyền truy cập theo trang và tài khoản.",
}


def page_header(title: str, eyebrow: str = "Phân tích giá", chips: list[str] | None = None, desc: str | None = None):
    """Đầu trang dạng băng rôn: nhãn nhóm + tiêu đề + mô tả một câu + "chip" thông tin (thời điểm cập nhật luôn có);
    nền có vòng tròn trang trí (cùng ngôn ngữ với trang Giới thiệu)."""
    t = updated_at()
    items = [f"<span class='lv'></span>Cập nhật <b>{t:%H:%M · %d/%m/%Y}</b>"] + (chips or [])
    desc = desc if desc is not None else PAGE_DESC.get(title, "")
    st.html(f"""<div class='ds-ph'><i class='r1'></i><i class='r2'></i>
      <p class='ds-eyebrow'>{esc(eyebrow)}</p><h1>{esc(title)}</h1>{f'<p class=ds-pd>{esc(desc)}</p>' if desc else ''}
      <div class='ds-meta'>{''.join(f"<span class='ds-chip' title='Thời điểm dữ liệu được xuất sang kho phân tích'>{c}</span>"
                                    if i == 0 else f"<span class='ds-chip'>{c}</span>" for i, c in enumerate(items))}</div></div>""")
    filter_strip()


def _reset_filters() -> None:
    from data import LATEST, SUPERMARKETS

    st.session_state["g_date"] = LATEST
    st.session_state["g_sites"] = list(SUPERMARKETS)
    if "g_sites_w" in st.session_state:
        st.session_state["g_sites_w"] = list(SUPERMARKETS)


def filter_strip() -> None:
    """Dải nhắc "Đang lọc" khi bộ lọc khác mặc định (ngày cũ / bớt siêu thị) + nút bỏ lọc – chỉ nhắc bộ lọc mà
    TRANG HIỆN TẠI thực sự dùng (data.DATE_PAGES / SITE_PAGES)."""
    from data import DATE_PAGES, LATEST, SITE_PAGES, SUPERMARKETS

    page = st.session_state.get("_page")
    d = st.session_state.get("g_date", LATEST)
    s = st.session_state.get("g_sites") or SUPERMARKETS
    parts = []
    if d != LATEST and page in DATE_PAGES:
        parts.append(f"ngày <b>{d:%d/%m/%Y}</b>")
    if set(s) != set(SUPERMARKETS) and page in SITE_PAGES:
        parts.append(f"<b>{len(s)}/{len(SUPERMARKETS)}</b> siêu thị ({esc(', '.join(s))})")
    if not parts:
        return
    with st.container(horizontal=True, key="fstrip", vertical_alignment="center"):
        st.html("<div class='ds-fs'><span class='dot'></span>Đang xem theo bộ lọc chung: " + " · ".join(parts) + "</div>",
                width="stretch")
        st.button("Bỏ lọc", icon=":material/filter_alt_off:", on_click=_reset_filters, key="fs_reset")


def link_card(key: str, body_html: str, page: str | None, query_params: dict | None = None,
              label: str = "Xem chi tiết") -> None:
    """Thẻ bấm được cả khối: nội dung HTML + một st.page_link phủ kín thẻ (chuyển trang trong ứng dụng, không tải lại
    trình duyệt -> không mất phiên đăng nhập). page=None: thẻ thường (vd. vai trò không được xem trang đích)."""
    with st.container(key=f"lc_{key}"):
        st.html(body_html)
        if page:
            st.page_link(page, label=label, query_params=query_params)


def picked_index(state) -> int | None:
    """Chỉ số điểm / cột người dùng vừa bấm trên biểu đồ (on_select="rerun" + series.selectedMode) – None nếu chưa chọn.
    Dạng trả về của st.echarts_chart: {"selection": {"selected": [{"series_index", "data_indices": [i]}], ...}}."""
    try:
        for s in state["selection"]["selected"]:
            if s.get("data_indices"):
                return int(s["data_indices"][0])
    except (KeyError, TypeError, AttributeError):
        pass
    return None


def section(title: str, desc: str | None = None, n: int | None = None):
    """Tiêu đề mục (kiểu infographic): số thứ tự nhỏ + tên mục + mô tả canh phải (tự viết hoa chữ đầu), gạch chân mảnh."""
    desc = desc[:1].upper() + desc[1:] if desc else desc
    st.html(f"<div class='ds-sec'>{f'<span class=n>{n:02d}</span>' if n else ''}<span class='t'>{esc(title)}</span>"
            f"{f'<span class=d>{esc(desc)}</span>' if desc else ''}</div>")


def card_title(title: str, sub: str | None = None, icon: str | None = None, click: str | None = None):
    """Tiêu đề thẻ = kết luận; sub = cách đọc / phạm vi dữ liệu. click = nhãn nhỏ góc phải báo biểu đồ trong thẻ bấm
    được (vd. "Bấm để lọc") – thay cho câu gợi ý trong dòng phụ. (icon: giữ tham số cũ, không dùng)."""
    badge = f"<span class='ds-click'><i>ads_click</i>{esc(click)}</span>" if click else ""
    st.html(f"<div class='ds-ht'><p class='ds-h'>{esc(title)}</p>{badge}</div>"
            + (f"<p class='ds-sub'>{esc(sub)}</p>" if sub else ""))


# ------------------------------------------------------------------ drill-down: chọn trên biểu đồ -> lọc bên dưới
def dkey(base: str) -> str:
    """Key của biểu đồ drill-down. Bỏ chọn = đổi key (biểu đồ được tạo lại, không còn phần đang chọn) – Streamlit
    không cho gán lại trạng thái chọn của biểu đồ."""
    return f"{base}.{st.session_state.get('_dk', {}).get(base, 0)}"


def _undrill(bases: list[str]) -> None:
    dk = dict(st.session_state.get("_dk", {}))
    for b in bases:
        dk[b] = dk.get(b, 0) + 1
    st.session_state["_dk"] = dk


def drill_chips(items: list[tuple[str, str | list[str]]]) -> None:
    """Dải "Đang lọc theo biểu đồ:" + một chip cho mỗi phần đang chọn, items = [(nhãn, key gốc của biểu đồ)];
    bấm chip (✕) = bỏ chọn trên biểu đồ đó. Đặt ngay trên danh sách đang bị lọc."""
    if not items:
        return
    import hashlib

    groups = [[b] if isinstance(b, str) else list(b) for _, b in items]
    h = hashlib.md5("|".join(",".join(g) for g in groups).encode()).hexdigest()[:8]
    with st.container(horizontal=True, key=f"dchip_{h}", vertical_alignment="center"):
        st.html("<span class='ds-dl'>Đang lọc theo biểu đồ:</span>", width="content")
        for i, ((text, _), g) in enumerate(zip(items, groups)):
            st.button(text[:1].upper() + text[1:], key=f"dchip_{h}_{i}", icon=":material/close:",
                      icon_position="right", on_click=_undrill, args=(g,), help="Bỏ chọn phần này")
        if len(items) > 1:
            st.button("Bỏ tất cả", key=f"dchip_{h}_all", type="tertiary", on_click=_undrill,
                      args=([b for g in groups for b in g],))


def card(stripe: str | None = None, parent=None, **kw):
    """Thẻ trắng viền mảnh. stripe = màu dải mảnh trên đầu thẻ (vd. màu thương hiệu); parent = cột / tab chứa thẻ."""
    n = st.session_state.get("_card_n", 0) + 1
    st.session_state["_card_n"] = n
    c = (parent or st).container(key=f"card_{n}", **kw)
    if stripe:
        c.html(f"<div class='ds-stripe' style='background:{stripe}'></div>")
    return c


def sparkline_svg(values, color: str | None = None, w: int = 84, h: int = 28) -> str:
    color = color or T("faint")
    v = [float(x) for x in values if x is not None and not pd.isna(x)]
    if len(v) < 2 or max(v) == min(v):
        return ""
    import base64

    lo, hi = min(v), max(v)
    pts = [(i * (w - 4) / (len(v) - 1) + 2, h - 3 - (x - lo) / (hi - lo) * (h - 6)) for i, x in enumerate(v)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' width='{w}' height='{h}' viewBox='0 0 {w} {h}'>"
           f"<polyline points='{line}' fill='none' stroke='{color}' stroke-width='1.6' stroke-linejoin='round' "
           f"stroke-linecap='round'/><circle cx='{pts[-1][0]:.1f}' cy='{pts[-1][1]:.1f}' r='2.4' fill='{color}'/></svg>")
    # st.html lọc bỏ thẻ <svg> nhúng -> đưa vào <img> dạng data URI
    return f"<img class='sp' width='{w}' height='{h}' alt='' src='data:image/svg+xml;base64,{base64.b64encode(svg.encode()).decode()}'>"


def kpi_tiles(items: list[dict]) -> None:
    """Ô số liệu: dict(label, value, sub=None [được phép chứa HTML đã escape], spark=None, color=None)."""
    out = []
    for it in items:
        spark = sparkline_svg(it["spark"], it.get("color") or T("faint")) if it.get("spark") is not None else ""
        out.append(f"<div class='ds-kpi'><div class='l'>{esc(it['label'])}</div><div class='v'>{esc(it['value'])}</div>"
                   f"<div class='s'>{it.get('sub') or ''}</div>{spark}</div>")
    st.html(f"<div class='ds-kpis'>{''.join(out)}</div>")


def change(d, digits: int = 0, suffix: str = "", good_when_down: bool = True) -> str:
    """Chuỗi thay đổi có mũi tên + màu biến động giá (HTML)."""
    if d is None or pd.isna(d) or round(float(d), digits) == 0:
        return "không đổi"
    up = d > 0
    cls = ("ds-up" if up else "ds-down") if good_when_down else ("ds-down" if up else "ds-up")
    return f"<span class='{cls}'>{'▲' if up else '▼'} {num(abs(d), digits)}{suffix}</span>"


def brand_mark(site: str, size: int = 32) -> str:
    return f"<img class='ds-mark' src='{logo_url(site)}' width='{size}' height='{size}' alt='{esc(site)}'>"


def brand_lockup(site: str, size: int = 32, sub: str | None = None, font: int = 14) -> str:
    """"Logo chữ": biểu tượng + tên thương hiệu (+ dòng phụ)."""
    return (f"<span class='ds-lock'>{brand_mark(site, size)}<span><span class='nm' style='font-size:{font}px'>"
            f"{esc(site)}</span>{f'<br><span class=sb>{esc(sub)}</span>' if sub else ''}</span></span>")


def product_cards(df: pd.DataFrame, limit: int = 12, show_site: bool = True) -> None:
    """Thẻ sản phẩm có ảnh. Cột: product_name, site_name, price_vnd; tùy chọn: list_price_vnd, discount_pct,
    image_url, product_url, meta. Ảnh tải thẳng từ máy chủ website (không lưu lại); không có ảnh -> ô trống có chữ."""
    out = []
    for r in df.head(limit).to_dict("records"):
        img = r.get("image_url")
        im = (f"<img src='{esc(img)}' loading='lazy' referrerpolicy='no-referrer' alt=''>" if isinstance(img, str)
              else "<span class='na'>Website không cung cấp ảnh</span>")
        disc = r.get("discount_pct")
        badge = f"<span class='bg'>−{disc:.0f}%</span>" if disc and not pd.isna(disc) and disc >= 1 else ""
        lp = r.get("list_price_vnd")
        old = (f"<span class='old'>{vnd(lp)}</span>" if lp and not pd.isna(lp) and lp > (r.get("price_vnd") or 0)
               else "")
        site = r.get("site_name")
        foot = " · ".join(x for x in [esc(site) if show_site else "", esc(r.get("meta") or "")] if x)
        logo = f"<img src='{logo_url(site)}' alt=''>" if show_site and site else ""
        out.append(f"<a class='ds-card' href='{esc(r.get('product_url') or '#')}' target='_blank' rel='noopener'>{badge}"
                   f"<div class='im'>{im}</div><div class='bd'><div class='nm' title='{esc(r.get('product_name'))}'>"
                   f"{esc(r.get('product_name'))}</div><div><span class='pr'>{vnd(r.get('price_vnd'))}</span>{old}</div>"
                   f"<div class='ft'>{logo}{foot}</div></div></a>")
    st.html(f"<div class='ds-cards'>{''.join(out)}</div>")


def _vn_numbers(spec: dict) -> None:
    """Số kiểu Việt Nam (1.200 · 22,6) cho phần biểu đồ chưa tự định dạng: tooltip, trục giá trị, nhãn cột / đường.
    "localized" = Intl theo ngôn ngữ vi-VN (inject_css đặt). Pie: % làm tròn số nguyên (tránh "22.45%")."""
    tt = spec.get("tooltip")
    if isinstance(tt, dict):
        tt = {"confine": True, **tt}
        if "formatter" not in tt and "valueFormatter" not in tt:
            tt["valueFormatter"] = "localized"
        spec["tooltip"] = tt
    for k, default in (("xAxis", "category"), ("yAxis", "value")):
        ax = spec.get(k)
        if isinstance(ax, dict) and ax.get("type", default) == "value":
            lab = dict(ax.get("axisLabel") or {})
            lab.setdefault("formatter", "localized")
            spec[k] = {**ax, "axisLabel": lab}
    series = []
    for s in spec.get("series") or []:
        s = dict(s)
        if s.get("type") == "pie":
            s.setdefault("percentPrecision", 0)
        lab = s.get("label")
        if (isinstance(lab, dict) and lab.get("show") and "formatter" not in lab
                and s.get("type") in ("bar", "line", "scatter")):
            s["label"] = {**lab, "formatter": "localized"}
        series.append(s)
    if series:
        spec["series"] = series


def vn_item(value, text: str | None = None, tip: str | None = None, **extra) -> dict:
    """Một điểm dữ liệu (series.data) có nhãn (text) / tooltip (tip) viết sẵn kiểu Việt Nam – dùng khi nhãn cần số lẻ
    hoặc đơn vị (vd. "−12,5%"), vì template {c} của ECharts in số thô ("-12.5"). extra: itemStyle, label (vị trí)…"""
    d = {"value": value, **extra}
    if text is not None:
        d["label"] = {**(extra.get("label") or {}), "formatter": text}
    if tip is not None:
        d["tooltip"] = {"formatter": tip}
    return d


def chart(spec: dict, height: int = 300, alt: str | None = None, **kw):
    """st.echarts_chart dùng chung (theme Streamlit = màu chữ, lưới theo config.toml)."""
    spec = dict(spec)
    spec.setdefault("textStyle", {"fontFamily": "Be Vietnam Pro, sans-serif"})
    # tương tác chung (khung biểu đồ của Streamlit đã có sẵn nút xem bảng số liệu / tải / toàn màn hình):
    # tooltip không tràn khung; trục danh mục dài (> 20 điểm) có thanh kéo để phóng to một đoạn; số kiểu Việt Nam.
    _vn_numbers(spec)
    xa = spec.get("xAxis")
    if (isinstance(xa, dict) and xa.get("type") == "category" and len(xa.get("data") or []) > 20
            and "dataZoom" not in spec):
        spec["dataZoom"] = [{"type": "slider", "height": 14, "bottom": 4, "brushSelect": False,
                             "borderColor": "transparent", "fillerColor": "rgba(216,34,49,.12)"}]
        if isinstance(spec.get("grid"), dict):
            spec["grid"] = {**spec["grid"], "bottom": (spec["grid"].get("bottom") or 0) + 26}
    return st.echarts_chart(spec, height=height, alt=alt, **kw)


def delta(x, digits: int = 0, suffix: str = ""):
    """Delta cho st.metric: chuỗi có dấu kiểu Việt Nam; 0 -> số 0 (xám, không mũi tên)."""
    if x is None or pd.isna(x):
        return None
    if round(float(x), digits) == 0:
        return 0
    return ("+" if x > 0 else "-") + num(abs(x), digits) + suffix


# ------------------------------------------------------------------ định dạng số kiểu Việt Nam
def num(x, digits: int = 0) -> str:
    if x is None or pd.isna(x):
        return "–"
    s = f"{x:,.{digits}f}"
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def vnd(x) -> str:
    return "–" if x is None or pd.isna(x) else num(x) + "đ"


def pct(x, digits: int = 1, sign: bool = False) -> str:
    if x is None or pd.isna(x):
        return "–"
    return ("+" if sign and x > 0 else "") + num(x, digits) + "%"


def fmt_table(df: pd.DataFrame, money=(), percent=(), signed_percent=(), ints=()):
    """Bảng định dạng kiểu Việt Nam mà vẫn sắp xếp theo giá trị số."""
    f = {c: vnd for c in money}
    f |= {c: pct for c in percent}
    f |= {c: (lambda v: pct(v, sign=True)) for c in signed_percent}
    f |= {c: num for c in ints}
    return df.style.format(f, na_rep="–")


# ------------------------------------------------------------------ xuất Excel
def to_excel(df: pd.DataFrame, labels: dict[str, str] | None = None, sheet: str = "Dữ liệu",
             info: dict[str, str] | None = None) -> bytes:
    """DataFrame -> file .xlsx (số giữ là số để lọc / tính tiếp trong Excel), kèm sheet "Thông tin"."""
    import io

    from openpyxl.utils import get_column_letter

    out = df.copy()
    if labels:
        out = out[[c for c in labels if c in out.columns]].rename(columns=labels)
    for c in out.columns:                      # Excel không nhận datetime có múi giờ
        if isinstance(out[c].dtype, pd.DatetimeTZDtype):
            out[c] = out[c].dt.tz_convert("Asia/Ho_Chi_Minh").dt.tz_localize(None)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        out.to_excel(xw, sheet_name=sheet[:31], index=False)
        ws = xw.sheets[sheet[:31]]
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for i, col in enumerate(out.columns, start=1):
            sample = out[col].astype(str).str.len().quantile(0.9) if len(out) else 0
            letter = get_column_letter(i)
            ws.column_dimensions[letter].width = min(60, max(10, len(str(col)) + 2, int(sample) + 2))
            fmt = None
            if pd.api.types.is_datetime64_any_dtype(out[col]):
                fmt = "DD/MM/YYYY"
            elif pd.api.types.is_numeric_dtype(out[col]) and not pd.api.types.is_bool_dtype(out[col]):
                fmt = "#,##0" if ("(đ)" in str(col) or pd.api.types.is_integer_dtype(out[col])) else "#,##0.0"
            if fmt:
                for cell in ws[letter][1:]:
                    cell.number_format = fmt
        if info:
            meta = pd.DataFrame(list(info.items()), columns=["Mục", "Giá trị"])
            meta.to_excel(xw, sheet_name="Thông tin", index=False)
            xw.sheets["Thông tin"].column_dimensions["A"].width = 22
            xw.sheets["Thông tin"].column_dimensions["B"].width = 90
    return buf.getvalue()


def excel_button(df: pd.DataFrame, name: str, labels: dict[str, str] | None = None, note: str | None = None,
                 key: str | None = None) -> None:
    """Nút "Tải Excel" cho một bảng; ẩn với tài khoản không có quyền xuất (khách demo)."""
    from auth import ROLES, can_export
    from data import exported_at, selected_sites, selected_snapshot

    auth = st.session_state.get("auth")
    if not can_export(auth):
        return
    now = pd.Timestamp.now(tz="Asia/Ho_Chi_Minh")
    t = pd.Timestamp(exported_at())
    t = t.tz_convert("Asia/Ho_Chi_Minh") if t.tzinfo else t
    info = {
        "Bảng": name,
        "Số dòng": f"{len(df):,}".replace(",", "."),
        "Dữ liệu (bộ lọc chung)": str(selected_snapshot()),
        "Siêu thị (bộ lọc chung)": ", ".join(selected_sites(SUPERMARKETS)),
        "Dữ liệu cập nhật lúc": f"{t:%H:%M %d/%m/%Y}",
        "Người xuất": (f"{auth['user']} ({ROLES[auth['role']][0]})" if auth else "chế độ phát triển"),
        "Thời điểm xuất": f"{now:%H:%M %d/%m/%Y}",
        "Nguồn": "Hệ thống ELT – giá công khai trên website, thu thập tự động (Airflow + Selenium), "
                 "đã qua dbt test; file DuckDB tầng marts",
    }
    if note:
        info["Ghi chú"] = note
    import re
    import unicodedata

    ascii_name = unicodedata.normalize("NFKD", name.lower().replace("đ", "d")).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "_", ascii_name).strip("_")
    st.download_button(
        "Tải Excel", data=lambda: to_excel(df, labels, name[:31], info),
        file_name=f"{slug}_{now:%Y%m%d_%H%M}.xlsx", icon=":material/download:",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        key=key or f"xlsx_{slug}", on_click="ignore", help=f"{len(df):,} dòng".replace(",", "."))


# ------------------------------------------------------------------ ECharts
def hbar_sites(wide: pd.DataFrame, cat: str, sites: list[str], formatter: str = "localized",
               axis_formatter: str | None = None, stack: bool = False) -> dict:
    """Thanh ngang, mỗi website một series (màu cố định theo website). `wide`: cột cat + 1 cột / website.
    Chú giải tự xuống dòng (không cuộn "1/2" khi khung hẹp) – chừa chỗ 2 dòng khi có trên 3 website."""
    return {
        "dataset": {"source": wide},
        "legend": {"top": 0, "itemGap": 12, "itemWidth": 14, "itemHeight": 10},
        "grid": {"left": 8, "right": 24, "top": 32 if len(sites) <= 3 else 58, "bottom": 8, "containLabel": True},
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}, "valueFormatter": formatter},
        "xAxis": {"type": "value", **({"axisLabel": {"formatter": axis_formatter}} if axis_formatter else {})},
        "yAxis": {"type": "category", "inverse": True, "axisTick": {"show": False}},
        "series": [
            {"type": "bar", "name": s, "encode": {"x": s, "y": cat}, "itemStyle": site_style(s),
             "barGap": "15%", "barCategoryGap": "35%", **({"stack": "all"} if stack else {}),
             "emphasis": {"focus": "series"}}
            for s in sites
        ],
    }


def donut(df: pd.DataFrame, name: str, value: str, colors: list[str] | None = None,
          center_text: str | None = None) -> dict:
    df = df.assign(_txt=df[value].map(num))          # số đã định dạng kiểu Việt Nam cho tooltip
    opt = {
        "dataset": {"source": df},
        "tooltip": {"trigger": "item", "formatter": "{b}: {@_txt} ({d}%)"},
        "legend": {"bottom": 0, "icon": "circle"},
        "series": [{
            "type": "pie", "radius": ["48%", "72%"], "center": ["50%", "44%"],
            "itemStyle": {"borderWidth": 3, "borderColor": "transparent"},
            "padAngle": 2,
            "label": {"show": False},
            "emphasis": {"label": {"show": True, "fontSize": 14, "fontWeight": "bold",
                                   "formatter": "{d}%"}},
            "encode": {"itemName": name, "value": value},
        }],
    }
    if colors:
        opt["color"] = colors
    if center_text:
        opt["graphic"] = [{"type": "text", "left": "center", "top": "40%",
                           "style": {"text": center_text, "fontSize": 18, "fontWeight": "bold",
                                     "fill": T("muted")}}]
    return opt


def gauge(value: float, name: str, color: str) -> dict:
    return {
        "series": [{
            "type": "gauge", "startAngle": 210, "endAngle": -30, "min": 0, "max": 100,
            "radius": "88%", "center": ["50%", "58%"],
            "progress": {"show": True, "width": 14, "roundCap": True, "itemStyle": {"color": color}},
            "axisLine": {"lineStyle": {"width": 14}},
            "pointer": {"show": False}, "axisTick": {"show": False}, "splitLine": {"show": False},
            "axisLabel": {"show": False}, "anchor": {"show": False},
            "title": {"offsetCenter": [0, "30%"], "fontSize": 12},
            "detail": {"valueAnimation": True, "offsetCenter": [0, "-6%"], "fontSize": 26,
                       "fontWeight": "bold", "formatter": pct(value, 1)},
            "data": [{"value": round(float(value), 1), "name": name}],
        }]
    }

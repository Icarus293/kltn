"""Thành phần giao diện dùng chung: màu theo website, định dạng số kiểu Việt Nam, khung thẻ, biểu đồ ECharts.

Màu (khớp chartCategoricalColors trong .streamlit/config.toml, cố định theo thực thể – không đổi khi lọc):
  Bách Hóa Xanh = xanh ngọc · Lotte Mart = đỏ gạch · Co.op Online = xanh dương · Kingfoodmart = hồng sẫm
  · Siêu thị GO! = xanh lá · Lotteria = chàm · Domino's = vàng đất · The Coffee House = tím.
  Đã kiểm tra mù màu (cặp liền kề) cho nhóm siêu thị và nhóm chuỗi F&B, nền sáng và tối.
Tăng giá = đỏ, giảm giá = xanh lá (theo góc nhìn người mua); luôn kèm nhãn chữ, không dựa vào màu.
"""

import pandas as pd
import streamlit as st

SUPERMARKETS = ["Bách Hóa Xanh", "Lotte Mart", "Co.op Online", "Kingfoodmart", "Siêu thị GO!"]
FNB = ["Lotteria", "Domino's Pizza", "The Coffee House"]
SITES = SUPERMARKETS + FNB
_SITE_COLORS = {
    "light": ["#008A7B", "#C2410C", "#0369A1", "#BE185D", "#4D8A0C", "#5B5BD6", "#B7791F", "#7C3AED"],
    "dark": ["#1E9E93", "#E0703A", "#3A9BDA", "#E0558F", "#6A9E2E", "#7B76EE", "#C08A1C", "#9273E6"],
}
_STATUS = {
    "light": {"up": "#B91C1C", "down": "#3F7D20"},
    "dark": {"up": "#EF6A5A", "down": "#7DB45A"},
}
SITE_ICONS = {"Bách Hóa Xanh": ":material/storefront:", "Lotte Mart": ":material/local_mall:",
              "Co.op Online": ":material/shopping_cart:", "Kingfoodmart": ":material/workspace_premium:",
              "Siêu thị GO!": ":material/store:", "The Coffee House": ":material/local_cafe:",
              "Lotteria": ":material/lunch_dining:", "Domino's Pizza": ":material/local_pizza:"}


def _mode() -> str:
    try:
        return "dark" if st.context.theme.type == "dark" else "light"
    except Exception:
        return "light"


def site_color(site: str) -> str:
    return _SITE_COLORS[_mode()][SITES.index(site)] if site in SITES else "#7A7268"


def diverging_colors() -> list[str]:
    """Rẻ hơn (xanh lá) -> ngang mặt bằng (xám kem) -> đắt hơn (đỏ)."""
    return (["#3F7D20", "#A9C79A", "#EFE9DF", "#E8A396", "#B91C1C"] if _mode() == "light"
            else ["#7DB45A", "#3E5A30", "#2A2620", "#6E3530", "#EF6A5A"])


def status_color(kind: str) -> str:
    return _STATUS[_mode()][kind]


# Thang màu thứ bậc (vàng đất, khác hẳn màu các website): bậc giảm giá, biểu đồ nhiệt
_ORDINAL = {
    "light": ["#E3B866", "#C98F2E", "#A0650F", "#6B420A"],
    "dark": ["#6B4A12", "#9A6A1C", "#C99A3C", "#EBC97A"],
}
_SEQUENTIAL = {
    "light": ["#FBF3E2", "#F2D9A6", "#DDB15E", "#B7791F", "#7A4F10"],
    "dark": ["#211D18", "#4A3A1C", "#7A5A1F", "#B7862F", "#EBC97A"],
}


def ordinal_colors() -> list[str]:
    return _ORDINAL[_mode()]


def sequential_colors() -> list[str]:
    return _SEQUENTIAL[_mode()]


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


# ------------------------------------------------------------------ khung trang / thẻ
def page_header(title: str, icon: str, subtitle: str | None = None):
    from data import exported_at

    st.title(title, icon=icon, anchor=False)
    t = pd.Timestamp(exported_at())
    t = t.tz_convert("Asia/Ho_Chi_Minh") if t.tzinfo else t
    st.caption(f":material/update: Cập nhật **{t:%H:%M · %d/%m/%Y}** sau lượt chạy DAG `crawl_fnb`"
               + (f" · {subtitle}" if subtitle else ""))


def card_title(title: str, caption: str | None = None, icon: str | None = None):
    st.markdown(f"{icon + ' ' if icon else ''}**{title}**")
    if caption:
        st.caption(caption)


# ------------------------------------------------------------------ ECharts
def hbar_sites(wide: pd.DataFrame, cat: str, sites: list[str], formatter: str = "localized",
               axis_formatter: str | None = None, stack: bool = False) -> dict:
    """Thanh ngang, mỗi website một series (màu cố định theo website). `wide`: cột cat + 1 cột / website."""
    return {
        "dataset": {"source": wide},
        "legend": {"top": 0},
        "grid": {"left": 8, "right": 24, "top": 32, "bottom": 8, "containLabel": True},
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}, "valueFormatter": formatter},
        "xAxis": {"type": "value", **({"axisLabel": {"formatter": axis_formatter}} if axis_formatter else {})},
        "yAxis": {"type": "category", "inverse": True, "axisTick": {"show": False}},
        "series": [
            {"type": "bar", "name": s, "encode": {"x": s, "y": cat}, "itemStyle": {"color": site_color(s)},
             "barGap": "15%", "barCategoryGap": "35%", **({"stack": "all"} if stack else {}),
             "emphasis": {"focus": "series"}}
            for s in sites
        ],
    }


def donut(df: pd.DataFrame, name: str, value: str, colors: list[str] | None = None,
          center_text: str | None = None) -> dict:
    opt = {
        "dataset": {"source": df},
        "tooltip": {"trigger": "item", "formatter": "{b}: {@" + value + "} ({d}%)"},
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
                                     "fill": "#7A7268" if _mode() == "light" else "#B3A99B"}}]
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
                       "fontWeight": "bold", "formatter": "{value}%"},
            "data": [{"value": round(float(value), 1), "name": name}],
        }]
    }

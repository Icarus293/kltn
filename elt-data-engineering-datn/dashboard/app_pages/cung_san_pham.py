"""So giá CÙNG MỘT sản phẩm giữa các siêu thị (từ mart_product_match – ghép sản phẩm theo tên + quy cách).

Khác trang "So sánh siêu thị" (đơn giá trung vị cả nhóm hàng – phản ánh cơ cấu mặt hàng), trang này chỉ so các sản
phẩm đã được ghép là cùng thương hiệu, cùng loại, cùng quy cách -> trả lời đúng câu "cùng món hàng, mua ở đâu rẻ hơn".
"""

import duckdb
import pandas as pd
import streamlit as st

import ui
from data import q, selected_sites

ui.page_header("So giá cùng sản phẩm", ":material/join_inner:",
               "sản phẩm được ghép là **cùng thương hiệu, cùng loại, cùng quy cách** ở nhiều siêu thị – giá lần thu "
               "thập mới nhất của mỗi siêu thị")

try:
    df = q("""select m.*, c.category_name from marts.mart_product_match m
              left join marts.dim_category c using (category_group)
              where m.price_vnd is not null""")
except duckdb.CatalogException:   # tệp DuckDB chưa có bảng ghép (chưa chạy lượt biến đổi mới)
    st.info("Chưa có dữ liệu ghép sản phẩm. Bảng `mart_product_match` sẽ có sau lượt biến đổi tiếp theo "
            "(DAG `crawl_fnb` hoặc `transform_only`).", icon=":material/hourglass_top:")
    st.stop()
if df.empty:
    st.info("Chưa có dữ liệu ghép sản phẩm (model mart_product_match).", icon=":material/info:")
    st.stop()

sites = selected_sites([s for s in ui.SUPERMARKETS if s in set(df["site_name"])])
df = df[df["site_name"].isin(sites)]
# mỗi nhóm, mỗi siêu thị lấy giá thấp nhất (hiếm khi một siêu thị có 2 sản phẩm trong cùng nhóm)
g = (df.sort_values("price_vnd").groupby(["group_id", "site_name"], as_index=False)
     .agg(price=("price_vnd", "first"), name=("product_name", "first"), disc=("discount_pct", "first"),
          category=("category_name", "first"), sim=("best_similarity", "max")))
g = g[g.groupby("group_id")["site_name"].transform("nunique") >= 2]
if g.empty:
    st.info("Không có nhóm sản phẩm nào có mặt ở ít nhất 2 siêu thị đã chọn.", icon=":material/info:")
    st.stop()

g["median"] = g.groupby("group_id")["price"].transform("median")
g["min"] = g.groupby("group_id")["price"].transform("min")
g["index"] = 100 * g["price"] / g["median"]
g["is_min"] = g["price"] == g["min"]

# ---------------------------------------------------------------- KPI
by_site = (g.groupby("site_name")
           .agg(groups=("group_id", "nunique"), index=("index", "median"), cheapest=("is_min", "mean"))
           .reindex([s for s in ui.SUPERMARKETS if s in set(g["site_name"])]))
best = by_site["index"].idxmin()
spread = (g.groupby("group_id")["price"].max() / g.groupby("group_id")["price"].min() - 1) * 100
with st.grid(4, gap="medium"):
    st.metric("Nhóm sản phẩm so được", ui.num(g["group_id"].nunique()), icon=":material/join_inner:",
              border=True, height="stretch", help="Số sản phẩm có mặt ở ít nhất 2 siêu thị đang chọn")
    st.metric("Rẻ nhất khi cùng món", best, f"chỉ số {by_site.loc[best, 'index']:.1f}".replace(".", ","),
              delta_color="green", delta_arrow="off", icon=":material/savings:", border=True, height="stretch",
              help="Chỉ số giá cùng sản phẩm thấp nhất (100 = mức giữa của nhóm)")
    st.metric("Chênh lệch trung vị", ui.pct(spread.median(), 0, sign=True), icon=":material/balance:",
              border=True, height="stretch",
              help="Một sản phẩm bán ở nhiều siêu thị: nơi đắt nhất đắt hơn nơi rẻ nhất bao nhiêu % (trung vị)")
    st.metric("Độ chính xác ghép", "≈ 88%", icon=":material/verified:", border=True, height="stretch",
              help="Ước lượng trên 140 cặp gán nhãn tay; ngưỡng tương đồng tên 0,7")

left, right = st.columns([1, 1], gap="medium")
with left.container(border=True, height="stretch"):
    ui.card_title("Chỉ số giá cùng sản phẩm", "Trung vị của (giá siêu thị ÷ giá giữa của nhóm) × 100 · dưới 100 = "
                  "rẻ hơn mặt bằng", ":material/bar_chart:")
    data = by_site.reset_index()
    st.echarts_chart({
        "tooltip": {"trigger": "axis"},
        "grid": {"left": 8, "right": 40, "top": 8, "bottom": 8, "containLabel": True},
        "xAxis": {"type": "value", "min": 90, "max": 110},
        "yAxis": {"type": "category", "data": data["site_name"].tolist(), "inverse": True},
        "series": [{"type": "bar", "barWidth": 18,
                    "data": [{"value": round(v, 1), "itemStyle": {"color": ui.site_color(s), "borderRadius": 4}}
                             for s, v in zip(data["site_name"], data["index"])],
                    "label": {"show": True, "position": "right"},
                    "markLine": {"symbol": "none", "data": [{"xAxis": 100}], "label": {"formatter": "100"}}}],
    }, height=60 + 44 * len(data), alt="Chỉ số giá cùng sản phẩm theo siêu thị")
with right.container(border=True, height="stretch"):
    ui.card_title("Tỉ lệ rẻ nhất", "Trong các sản phẩm siêu thị có bán (và có ở siêu thị khác), bao nhiêu % "
                  "là nơi rẻ nhất", ":material/emoji_events:")
    st.echarts_chart({
        "tooltip": {"trigger": "axis"},
        "grid": {"left": 8, "right": 40, "top": 8, "bottom": 8, "containLabel": True},
        "xAxis": {"type": "value", "max": 100, "axisLabel": {"formatter": "{value}%"}},
        "yAxis": {"type": "category", "data": data["site_name"].tolist(), "inverse": True},
        "series": [{"type": "bar", "barWidth": 18,
                    "data": [{"value": round(100 * v, 1), "itemStyle": {"color": ui.site_color(s), "borderRadius": 4}}
                             for s, v in zip(data["site_name"], data["cheapest"])],
                    "label": {"show": True, "position": "right", "formatter": "{c}%"}}],
    }, height=60 + 44 * len(data), alt="Tỉ lệ sản phẩm siêu thị là nơi rẻ nhất")
st.caption(":material/info: Khác trang **So sánh siêu thị** (đơn giá trung vị cả nhóm hàng, phản ánh cơ cấu mặt "
           "hàng), ở đây chỉ so đúng cùng một món hàng – kết quả có thể khác nhau.")

# ---------------------------------------------------------------- bảng sản phẩm
with st.container(border=True):
    ui.card_title("Bảng so giá từng sản phẩm", "Mỗi dòng một sản phẩm; ô trống = siêu thị không bán hoặc chưa ghép "
                  "được", ":material/table:")
    c1, c2 = st.columns([2, 1])
    kw = c1.text_input("Tìm sản phẩm", placeholder="ví dụ: hảo hảo, nước mắm, sữa tươi", key="match_kw",
                       icon=":material/search:")
    cats = c2.multiselect("Nhóm hàng", sorted(g["category"].dropna().unique()), placeholder="Tất cả",
                          key="match_cats")
    names = g.sort_values("site_name").groupby("group_id")["name"].first()
    wide = g.pivot_table(index="group_id", columns="site_name", values="price", aggfunc="min")
    wide = wide[[s for s in ui.SUPERMARKETS if s in wide.columns]]
    out = pd.DataFrame({"Sản phẩm": names.reindex(wide.index),
                        "Nhóm hàng": g.groupby("group_id")["category"].first().reindex(wide.index)})
    out = out.join(wide)
    out["Rẻ nhất"] = wide.idxmin(axis=1)
    out["Chênh lệch"] = (wide.max(axis=1) / wide.min(axis=1) - 1) * 100
    out["Số siêu thị"] = wide.notna().sum(axis=1)
    if kw:
        out = out[out["Sản phẩm"].str.lower().str.contains(kw.lower().strip(), regex=False, na=False)]
    if cats:
        out = out[out["Nhóm hàng"].isin(cats)]
    out = out.sort_values(["Số siêu thị", "Sản phẩm"], ascending=[False, True])   # món bán ở nhiều nơi nhất lên trước
    st.dataframe(
        out, hide_index=True, alt="Bảng so giá cùng sản phẩm giữa các siêu thị",
        column_config={
            "Sản phẩm": st.column_config.TextColumn(width="large"),
            **{s: st.column_config.NumberColumn(s, format="localized") for s in wide.columns},
            "Chênh lệch": st.column_config.NumberColumn(format="%.0f%%",
                                                        help="Nơi đắt nhất đắt hơn nơi rẻ nhất bao nhiêu %"),
        })
    ui.excel_button(out, "So giá cùng sản phẩm",
                    note="Giá các cột siêu thị: đồng (giá bán thấp nhất của sản phẩm trong nhóm ở siêu thị đó). "
                         "Ghép tự động, độ chính xác ước tính ~88% – kiểm tra lại trước khi dùng.")
    st.caption(f"{len(out):,} sản phẩm".replace(",", ".") + " · tên hiển thị lấy theo một siêu thị trong nhóm; "
               "ghép tự động nên khoảng 1/8 nhóm có thể ghép nhầm (khác hương vị / phiên bản) – xem kỹ trước khi dùng.")

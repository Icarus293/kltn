"""So sánh các siêu thị theo nhóm hàng: đơn giá trung vị (đ/kg, đ/lít), khuyến mãi, chủng loại; chỉ số giá."""

import pandas as pd
import streamlit as st

import ui
from data import LATEST, pick_snapshot, q, site_dates, snapshot_filter

ui.page_header("So sánh siêu thị", ":material/compare_arrows:",
               "đơn giá **trung vị** – ít bị kéo lệch bởi vài sản phẩm quá đắt / quá rẻ")

METRICS = {
    "Đơn giá đ/kg": ("median_price_per_kg", "money"),
    "Đơn giá đ/lít": ("median_price_per_litre", "money"),
    "% đang giảm giá": ("discounted_share_pct", "pct"),
    "Mức giảm TB": ("avg_discount_pct", "pct"),
    "Số sản phẩm": ("product_count", "int"),
}

with st.container(horizontal=True, vertical_alignment="bottom", gap="medium"):
    d = pick_snapshot("cmp_date")
    label = st.segmented_control("Chỉ số", list(METRICS), default="Đơn giá đ/kg", required=True,
                                 key="metric", bind="query-params")
col, kind = METRICS[label]

cond, params = snapshot_filter(d)
df_all = q(f"select * from marts.mart_category_compare t where {cond} order by sort_order", *params)
present = [s for s in ui.SUPERMARKETS if s in set(df_all["site_name"])]
missing = [s for s in ui.SUPERMARKETS if s not in present]
if d == LATEST:
    sd = site_dates()
    st.caption(":material/info: Mỗi siêu thị lấy lần thu thập mới nhất: " + " · ".join(
        f"{r.site_name} {r.d:%d/%m}" for r in sd.itertuples() if r.site_name in ui.SUPERMARKETS))
elif missing:
    st.caption(f":material/info: Ngày {d:%d/%m} chưa có dữ liệu của **{', '.join(missing)}** "
               f"(chưa tới lượt thu thập hoặc máy tắt hôm đó) – chọn “{LATEST}” để so sánh đủ.")
with st.container(horizontal=True, vertical_alignment="bottom", gap="medium"):
    sites = st.pills("Siêu thị", present, selection_mode="multi", default=present, key="cmp_sites") or present
    only_all = st.toggle("Chỉ nhóm có ở mọi siêu thị đã chọn", value=False, key="only_all")

df = df_all[df_all["site_name"].isin(sites) & df_all[col].notna()]
n_sites = df.groupby("category_name")["site_name"].transform("nunique")
df = df[n_sites == len(sites)] if only_all else df[n_sites >= min(2, len(sites))]
if df.empty:
    st.info("Không có nhóm hàng nào có chỉ số này.", icon=":material/info:")
    st.stop()

wide = (df.pivot_table(index=["sort_order", "category_name"], columns="site_name", values=col)
        .reset_index().drop(columns="sort_order"))
cols = [s for s in ui.SITES if s in wide.columns]
fmt = {"money": "localized", "pct": "%.1f%%", "int": "%,d"}[kind]

# ---------------------------------------------------------------- chỉ số giá (chỉ số tiền)
show_index = kind == "money" and len(cols) >= 2
if show_index:
    w = wide.set_index("category_name")[cols]
    index = w.div(w.median(axis=1), axis=0) * 100           # 100 = mức giữa các siêu thị trong nhóm
    cheapest = w.idxmin(axis=1).dropna()
    dearest = w.idxmax(axis=1).dropna()
    spread = ((w.max(axis=1) / w.min(axis=1) - 1) * 100).dropna()
    top_cheap = cheapest.value_counts()
    top_dear = dearest.value_counts()
    with st.grid(3, gap="medium"):
        st.metric("Rẻ nhất ở nhiều nhóm nhất", top_cheap.index[0], f"{top_cheap.iloc[0]}/{len(cheapest)} nhóm",
                  delta_color="green", delta_arrow="off", icon=":material/savings:", border=True, height="stretch")
        st.metric("Đắt nhất ở nhiều nhóm nhất", top_dear.index[0], f"{top_dear.iloc[0]}/{len(dearest)} nhóm",
                  delta_color="red", delta_arrow="off", icon=":material/diamond:", border=True, height="stretch")
        st.metric("Chênh lệch đắt nhất / rẻ nhất", ui.pct(spread.median(), 0, sign=True),
                  icon=":material/balance:", border=True, height="stretch",
                  help="Trung vị các nhóm hàng: đơn giá siêu thị đắt nhất so với siêu thị rẻ nhất")

left, right = st.columns([3, 2], gap="medium") if show_index else (st.container(), None)
with left.container(border=True, height="stretch"):
    ui.card_title(label + " theo nhóm hàng", "Rê chuột để xem giá trị", ":material/bar_chart:")
    st.echarts_chart(ui.hbar_sites(wide, "category_name", cols, formatter=fmt,
                                   axis_formatter="compact" if kind == "money" else None),
                     height=60 + (14 * len(cols) + 14) * len(wide), alt=f"{label} theo nhóm hàng của từng siêu thị")

if show_index:
    with right.container(border=True, height="stretch"):
        ui.card_title("Ai rẻ hơn?", "Chỉ số giá: 100 = mức giữa các siêu thị trong nhóm · dưới 100 = rẻ hơn",
                      ":material/swap_horiz:")
        long = index.reset_index().melt(id_vars="category_name", var_name="site_name", value_name="idx").dropna()
        long["label"] = long["idx"].round(0).astype(int).astype(str)
        st.echarts_chart({
            "dataset": {"source": long[["category_name", "site_name", "idx", "label"]]},
            "tooltip": {"formatter": "{@category_name} · {@site_name}<br/>Chỉ số giá: {@label}"},
            "grid": {"left": 8, "right": 8, "top": 8, "bottom": 56, "containLabel": True},
            "xAxis": {"type": "category", "data": cols, "axisLabel": {"interval": 0}, "position": "top"},
            "yAxis": {"type": "category", "data": wide["category_name"].tolist(), "inverse": True},
            "visualMap": {"min": 50, "max": 150, "calculable": True, "orient": "horizontal", "left": "center",
                          "bottom": 0, "itemHeight": 200, "dimension": 2, "text": ["đắt hơn", "rẻ hơn"],
                          "inRange": {"color": ui.diverging_colors()}},
            "series": [{"type": "heatmap", "encode": {"x": "site_name", "y": "category_name"},
                        "label": {"show": True, "formatter": "{@label}"},
                        "itemStyle": {"borderWidth": 2, "borderColor": "transparent", "borderRadius": 6}}],
        }, height=60 + (14 * len(cols) + 14) * len(wide), alt="Chỉ số giá từng siêu thị theo nhóm hàng")

with st.expander("Bảng số liệu", icon=":material/table:"):
    show = wide.rename(columns={"category_name": "Nhóm hàng"})
    st.dataframe(ui.fmt_table(show, money=cols if kind == "money" else (),
                              percent=cols if kind == "pct" else (), ints=cols if kind == "int" else ()),
                 hide_index=True, alt=f"Bảng {label} theo nhóm hàng")

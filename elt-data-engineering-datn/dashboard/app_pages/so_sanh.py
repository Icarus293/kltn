"""So sánh các siêu thị theo nhóm hàng: đơn giá trung vị (đ/kg, đ/lít), khuyến mãi, chủng loại; chỉ số giá."""

import pandas as pd
import streamlit as st

import ui
from data import LATEST, q, selected_sites, selected_snapshot, site_dates, snapshot_filter

ui.page_header("So sánh siêu thị", ":material/compare_arrows:",
               "đơn giá **trung vị** – ít bị kéo lệch bởi vài sản phẩm quá đắt / quá rẻ")

METRICS = {
    "Đơn giá đ/kg": ("median_price_per_kg", "money"),
    "Đơn giá đ/lít": ("median_price_per_litre", "money"),
    "% đang giảm giá": ("discounted_share_pct", "pct"),
    "Mức giảm TB": ("avg_discount_pct", "pct"),
    "Số sản phẩm": ("product_count", "int"),
}

d = selected_snapshot()          # ngày + siêu thị: bộ lọc chung ở thanh bên
with st.container(horizontal=True, vertical_alignment="bottom", gap="medium"):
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
sites = selected_sites(present)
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
    unit_note = {"median_price_per_kg": " · chỉ tính nhóm hàng mà đa số sản phẩm bán theo kg",
                 "median_price_per_litre": " · chỉ tính nhóm hàng mà đa số sản phẩm bán theo lít"}.get(col, "")
    ui.card_title(label + " theo nhóm hàng", "Rê chuột để xem giá trị" + unit_note, ":material/bar_chart:")
    st.echarts_chart(ui.hbar_sites(wide, "category_name", cols, formatter=fmt,
                                   axis_formatter="compact" if kind == "money" else None),
                     height=60 + (14 * len(cols) + 14) * len(wide), alt=f"{label} theo nhóm hàng của từng siêu thị")

if show_index:
    with right.container(border=True, height="stretch"):
        ui.card_title("Ai rẻ hơn?", "Chỉ số giá: 100 = mức giữa các siêu thị trong nhóm · dưới 100 = rẻ hơn",
                      ":material/swap_horiz:")
        long = index.reset_index().melt(id_vars="category_name", var_name="site_name", value_name="idx").dropna()
        cats = wide["category_name"].tolist()
        # Ô màu đậm (xa mức 100) dùng chữ trắng, ô nhạt dùng chữ tối để luôn đọc được
        cells = [{"name": f"{r.category_name} · {r.site_name}",
                  "value": [cols.index(r.site_name), cats.index(r.category_name), round(r.idx)],
                  "label": {"color": "#fff" if abs(r.idx - 100) >= 30 else "#2b2b2b"}}
                 for r in long.itertuples()]
        # Tên dài xuống 2 dòng để không đè lên cột bên cạnh
        short = {"Bách Hóa Xanh": "Bách Hóa\nXanh", "Co.op Online": "Co.op\nOnline", "Lotte Mart": "Lotte\nMart",
                 "Kingfoodmart": "Kingfood-\nmart", "Siêu thị GO!": "Siêu thị\nGO!"}
        st.echarts_chart({
            "tooltip": {"formatter": "{b}<br/>Chỉ số giá: {@[2]}"},
            "grid": {"left": 8, "right": 8, "top": 8, "bottom": 56, "containLabel": True},
            "xAxis": {"type": "category", "data": [short.get(s, s) for s in cols], "position": "top",
                      "axisLabel": {"interval": 0, "fontSize": 11, "lineHeight": 14}},
            "yAxis": {"type": "category", "data": cats, "inverse": True},
            "visualMap": {"min": 50, "max": 150, "calculable": True, "orient": "horizontal", "left": "center",
                          "bottom": 0, "itemHeight": 200, "dimension": 2, "text": ["đắt hơn", "rẻ hơn"],
                          "inRange": {"color": ui.diverging_colors()}},
            "series": [{"type": "heatmap", "data": cells,
                        "label": {"show": True, "formatter": "{@[2]}", "fontWeight": 600},
                        "itemStyle": {"borderWidth": 2, "borderColor": "transparent", "borderRadius": 6}}],
        }, height=60 + (14 * len(cols) + 14) * len(wide), alt="Chỉ số giá từng siêu thị theo nhóm hàng")

with st.expander("Bảng số liệu", icon=":material/table:"):
    show = wide.rename(columns={"category_name": "Nhóm hàng"})
    st.dataframe(ui.fmt_table(show, money=cols if kind == "money" else (),
                              percent=cols if kind == "pct" else (), ints=cols if kind == "int" else ()),
                 hide_index=True, alt=f"Bảng {label} theo nhóm hàng")
    ui.excel_button(show, f"So sánh {label}", key="xlsx_so_sanh_nhom")

# ---------------------------------------------------------------- tìm một sản phẩm ở mọi siêu thị
with st.container(border=True):
    ui.card_title("Tìm sản phẩm ở mọi siêu thị",
                  "Gõ một phần tên – so đơn giá chuẩn (đ/kg, đ/lít, đ/đơn vị) giữa các siêu thị, lần thu thập mới nhất",
                  ":material/search:")
    kw = st.text_input("Tên sản phẩm", placeholder="ví dụ: sữa tươi, trứng gà, nước mắm, gạo ST25",
                       key="cmp_search", icon=":material/search:")
    if kw:
        words = [w for w in kw.lower().split() if w]
        cond = " and ".join(["lower(p.product_name) like ?"] * len(words))
        found = q(f"""
            select s.site_name, p.product_name, f.price_vnd, f.list_price_vnd, f.discount_pct,
                   f.std_unit_price_vnd, f.std_unit, p.product_url
            from marts.fct_price_daily f
            join marts.dim_product p using (product_key)
            join marts.dim_site s on s.site = f.site
            join (select site, max(snapshot_date) as d from marts.fct_price_daily group by site) l
              on l.site = f.site and l.d = f.snapshot_date
            where {cond}
            order by f.std_unit is null, f.std_unit, f.std_unit_price_vnd
            limit 2000""", *[f"%{w}%" for w in words])
        if found.empty:
            st.info("Không tìm thấy sản phẩm.", icon=":material/search_off:")
        else:
            by = (found.dropna(subset=["std_unit_price_vnd"])
                  .groupby(["std_unit", "site_name"])["std_unit_price_vnd"].median().reset_index())
            if not by.empty:
                unit = found["std_unit"].value_counts().idxmax()          # đơn vị của nhiều sản phẩm khớp nhất
                u = by[by["std_unit"] == unit].sort_values("std_unit_price_vnd")
                n_unit = int((found["std_unit"] == unit).sum())
                st.markdown(f"**{len(found)}** sản phẩm khớp ({n_unit} tính theo đ/{unit}) · đơn giá **trung vị** đ/{unit}: " + " · ".join(
                    f"{'**' if i == 0 else ''}{r.site_name} {ui.vnd(r.std_unit_price_vnd)}{'** (rẻ nhất)' if i == 0 else ''}"
                    for i, r in enumerate(u.itertuples())))
            # nhóm đơn vị chính (nhiều sản phẩm nhất) lên trước, trong nhóm xếp đơn giá tăng dần
            main = found["std_unit"].value_counts().idxmax() if found["std_unit"].notna().any() else None
            found = (found.assign(_k=(found["std_unit"] != main).astype(int))
                     .sort_values(["_k", "std_unit", "std_unit_price_vnd"], na_position="last").drop(columns="_k"))
            st.dataframe(
                ui.fmt_table(found, money=["price_vnd", "list_price_vnd", "std_unit_price_vnd"]),
                hide_index=True, alt=f"Sản phẩm khớp '{kw}' ở các siêu thị",
                column_config={
                    "site_name": "Siêu thị", "product_name": st.column_config.TextColumn("Sản phẩm", width="large"),
                    "price_vnd": "Giá bán", "list_price_vnd": "Giá gốc",
                    "discount_pct": st.column_config.NumberColumn("Giảm %", format="%.0f"),
                    "std_unit_price_vnd": "Đơn giá chuẩn", "std_unit": "Theo",
                    "product_url": st.column_config.LinkColumn("Link", display_text="Mở"),
                })
            ui.excel_button(found, f"Tìm sản phẩm {kw}", {
                "site_name": "Siêu thị", "product_name": "Sản phẩm", "price_vnd": "Giá bán (đ)",
                "list_price_vnd": "Giá gốc (đ)", "discount_pct": "Giảm (%)", "std_unit_price_vnd": "Đơn giá chuẩn (đ)",
                "std_unit": "Theo đơn vị", "product_url": "Link"},
                note=f"Từ khóa: “{kw}” · lần thu thập mới nhất của mỗi siêu thị", key="xlsx_so_sanh_tim")

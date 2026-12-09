"""Menu các chuỗi F&B (Lotteria, Domino's...): nhóm món, combo so với món lẻ, giá mỗi người."""

import pandas as pd
import streamlit as st

import ui
from data import q

ui.page_header("Menu chuỗi F&B", ":material/lunch_dining:")

menu_dates = q("select distinct snapshot_date from marts.mart_fnb_menu order by 1 desc")["snapshot_date"]
chains = q("""select distinct s.site_name from marts.mart_fnb_menu m join marts.dim_site s using (site)""")["site_name"]
chains = [c for c in ui.SITES if c in set(chains)]
# ---------------------------------------------------------------- so sánh các chuỗi (lần thu thập mới nhất)
allm = q("""select s.site_name, m.* from marts.mart_fnb_menu m join marts.dim_site s using (site)
            join (select site, max(snapshot_date) as d from marts.mart_fnb_menu group by site) l
              on l.site = m.site and l.d = m.snapshot_date""")
with st.container(border=True):
    ui.card_title("So sánh các chuỗi", "Lần thu thập mới nhất của mỗi chuỗi · giá trung vị (nghìn đồng)",
                  ":material/compare:")
    with st.grid(len(chains), gap="medium", min_column_width=220):
        for c in chains:
            m = allm[allm["site_name"] == c]
            st.metric(c, f"{len(m)} món", f"{int(m['is_combo'].sum())} combo", delta_color="off", delta_arrow="off",
                      icon=ui.SITE_ICONS.get(c), border=True, height="stretch",
                      help="Giá giữa món lẻ: " + ui.vnd(m.loc[~m["is_combo"], "price_vnd"].median()))
    comp = pd.DataFrame({"loai": ["Món lẻ", "Combo / set"]})
    for c in chains:
        m = allm[allm["site_name"] == c]
        comp[c] = [m.loc[~m["is_combo"], "price_vnd"].median() / 1000, m.loc[m["is_combo"], "price_vnd"].median() / 1000]
    st.echarts_chart(ui.hbar_sites(comp, "loai", chains, formatter="%.0fk", axis_formatter="{value}k"),
                     height=60 + 2 * (14 * len(chains) + 30),
                     alt="Giá trung vị món lẻ và combo của các chuỗi F&B")

with st.container(horizontal=True, vertical_alignment="bottom", gap="medium"):
    d = st.selectbox("Ngày thu thập", [x.date() for x in menu_dates], format_func=lambda x: x.strftime("%d/%m/%Y"),
                     key="fnb_date", width=180)
    chain = st.segmented_control("Chuỗi", chains, default=chains[0], required=True, key="fnb_chain")
df = q("""select m.* from marts.mart_fnb_menu m join marts.dim_site s using (site)
          where m.snapshot_date = ? and s.site_name = ?""", d, chain)
if df.empty:
    st.info("Không có dữ liệu menu ngày này.", icon=":material/info:")
    st.stop()
combo, single = df[df["is_combo"]], df[~df["is_combo"]]
lotteria = ui.site_color(chain)          # màu của chuỗi đang xem

with st.grid(4, gap="medium"):
    st.metric("Số món", ui.num(len(df)), icon=":material/restaurant_menu:", border=True, height="stretch")
    st.metric("Combo / set", ui.num(len(combo)), icon=":material/fastfood:", border=True, height="stretch")
    st.metric("Giá giữa – món lẻ", ui.vnd(single["price_vnd"].median()), icon=":material/lunch_dining:",
              border=True, height="stretch", help="Trung vị giá các món lẻ")
    st.metric("Giá giữa – combo", ui.vnd(combo["price_vnd"].median()), icon=":material/group:",
              border=True, height="stretch", help="Trung vị giá các combo / set")

left, right = st.columns([3, 2], gap="medium")
with left.container(border=True, height="stretch"):
    ui.card_title("Giá theo nhóm món", "Thấp nhất – trung vị – cao nhất (nghìn đồng)", ":material/bar_chart:")
    g = (df.groupby("menu_group")["price_vnd"].agg(["min", "median", "max", "size"])
         .sort_values("median", ascending=False).reset_index())
    g["Thấp nhất"] = g["min"] / 1000
    g["khoảng"] = (g["max"] - g["min"]) / 1000
    g["Trung vị"] = g["median"] / 1000
    g["Cao nhất"] = g["max"] / 1000
    band = {"type": "bar", "stack": "range", "barWidth": 14, "silent": True}
    st.echarts_chart({
        "dataset": {"source": g[["menu_group", "Thấp nhất", "khoảng", "Trung vị", "Cao nhất", "size"]]},
        "grid": {"left": 8, "right": 24, "top": 16, "bottom": 8, "containLabel": True},
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}, "valueFormatter": "%.0fk"},
        "xAxis": {"type": "value", "axisLabel": {"formatter": "{value}k"}},
        "yAxis": {"type": "category", "inverse": True, "axisTick": {"show": False}},
        "series": [
            {**band, "name": "Thấp nhất", "encode": {"x": "Thấp nhất", "y": "menu_group"},
             "itemStyle": {"opacity": 0}, "tooltip": {"show": False}},
            {**band, "name": "Khoảng giá", "encode": {"x": "khoảng", "y": "menu_group",
                                                      "tooltip": ["Thấp nhất", "Cao nhất"]},
             "itemStyle": {"color": lotteria, "opacity": 0.3}},
            {"type": "scatter", "name": "Trung vị", "encode": {"x": "Trung vị", "y": "menu_group"},
             "symbolSize": 16, "itemStyle": {"color": lotteria}},
        ],
    }, height=60 + 34 * len(g), alt=f"Khoảng giá và giá trung vị theo nhóm món {chain}")

with right.container(border=True, height="stretch"):
    ui.card_title("Combo hay món lẻ", "Cơ cấu menu", ":material/donut_large:")
    mix = pd.DataFrame({"loai": ["Combo / set", "Món lẻ"], "n": [len(combo), len(single)]})
    st.echarts_chart(ui.donut(mix, "loai", "n", colors=[lotteria, "#D9D2C5"], center_text=f"{len(df)} món"),
                     height=60 + 34 * len(g), alt="Tỉ trọng combo và món lẻ trong menu")

per = df[df["serves_people"].notna()].sort_values("price_per_person_vnd")
if not per.empty:
    with st.container(border=True):
        ui.card_title("Giá mỗi người của combo nhóm", "Combo ghi khẩu phần (“2 NGƯỜI”…) – giá chia theo số người",
                      ":material/groups:")
        per = per.assign(k=per["price_per_person_vnd"] / 1000, ten=per["product_name"] + " · " + per["serving_text"])
        st.echarts_chart({
            "dataset": {"source": per[["ten", "k"]]},
            "grid": {"left": 8, "right": 40, "top": 8, "bottom": 8, "containLabel": True},
            "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}, "valueFormatter": "%.1fk / người"},
            "xAxis": {"type": "value", "axisLabel": {"formatter": "{value}k"}},
            "yAxis": {"type": "category", "axisTick": {"show": False}},
            "series": [{"type": "bar", "encode": {"x": "k", "y": "ten"}, "itemStyle": {"color": lotteria},
                        "label": {"show": True, "position": "right", "formatter": "{@k}k"}}],
        }, height=60 + 28 * len(per), alt="Giá mỗi người của các combo nhóm")

with st.container(border=True):
    ui.card_title("Danh sách món", None, ":material/list_alt:")
    view = df.sort_values(["menu_group", "price_vnd"])[
        ["product_name", "menu_group", "is_combo", "serving_text", "price_vnd", "price_per_person_vnd",
         "list_price_vnd", "price_change_type", "product_url"]].copy()
    view["serving_text"] = view["serving_text"].fillna("–")
    view["price_change_type"] = view["price_change_type"].map(
        {"tang_gia": "Tăng giá", "giam_gia": "Giảm giá", "khong_doi": "Không đổi", "moi_xuat_hien": "Mới"})
    st.dataframe(ui.fmt_table(view, money=["price_vnd", "price_per_person_vnd", "list_price_vnd"]),
                 hide_index=True, alt=f"Danh sách món {chain}",
                 column_config={"product_name": st.column_config.TextColumn("Món", width="medium"),
                                "menu_group": "Nhóm", "is_combo": st.column_config.CheckboxColumn("Combo"),
                                "serving_text": "Khẩu phần", "price_vnd": "Giá",
                                "price_per_person_vnd": "Giá / người", "list_price_vnd": "Giá gốc",
                                "price_change_type": "So với lần trước",
                                "product_url": st.column_config.LinkColumn("Link", display_text="Mở")})
    ui.excel_button(view, f"Menu {chain}", {
        "product_name": "Món", "menu_group": "Nhóm", "is_combo": "Combo", "serving_text": "Khẩu phần",
        "price_vnd": "Giá (đ)", "price_per_person_vnd": "Giá / người (đ)", "list_price_vnd": "Giá gốc (đ)",
        "price_change_type": "So với lần trước", "product_url": "Link"})

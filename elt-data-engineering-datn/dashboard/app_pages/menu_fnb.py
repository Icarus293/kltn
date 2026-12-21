"""Menu các chuỗi F&B (Lotteria, Domino's...): nhóm món, combo so với món lẻ, giá mỗi người."""

import pandas as pd
import streamlit as st

import ui
from data import q

ui.page_header("Menu chuỗi F&B")

menu_dates = q("select distinct snapshot_date from marts.mart_fnb_menu order by 1 desc")["snapshot_date"]
chains = q("""select distinct s.site_name from marts.mart_fnb_menu m join marts.dim_site s using (site)""")["site_name"]
chains = [c for c in ui.SITES if c in set(chains)]
# ---------------------------------------------------------------- so sánh các chuỗi (lần thu thập mới nhất)
allm = q("""select s.site_name, m.* from marts.mart_fnb_menu m join marts.dim_site s using (site)
            join (select site, max(snapshot_date) as d from marts.mart_fnb_menu group by site) l
              on l.site = m.site and l.d = m.snapshot_date""")
allm["menu_group"] = ui.menu_group(allm["menu_group"])
with ui.card():
    med = {c: allm.loc[(allm["site_name"] == c) & ~allm["is_combo"], "price_vnd"].median() for c in chains}
    hi_c = max(med, key=lambda c: med[c] or 0)
    ui.card_title(f"{hi_c} có giá món lẻ trung vị cao nhất ({ui.vnd(med[hi_c])})",
                  "Lần thu thập mới nhất của mỗi chuỗi · giá trung vị món lẻ và combo (nghìn đồng)")
    st.html("<div class='ds-kpis'>" + "".join(
        f"<div class='ds-kpi'>{ui.brand_lockup(c, 32)}<div class='v' style='margin-top:10px'>"
        f"{len(allm[allm['site_name'] == c])} món</div><div class='s'>"
        f"{int(allm.loc[allm['site_name'] == c, 'is_combo'].sum())} combo · món lẻ trung vị {ui.vnd(med[c])}</div></div>"
        for c in chains) + "</div>")
    comp = pd.DataFrame({"loai": ["Món lẻ", "Combo / set"]})
    for c in chains:
        m = allm[allm["site_name"] == c]
        comp[c] = [m.loc[~m["is_combo"], "price_vnd"].median() / 1000, m.loc[m["is_combo"], "price_vnd"].median() / 1000]
    ui.chart(ui.hbar_sites(comp, "loai", chains, formatter="%.0fk", axis_formatter="{value}k"),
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
df["menu_group"] = ui.menu_group(df["menu_group"])          # BEST SELLER -> Bán chạy, Drinks -> Đồ uống…
combo, single = df[df["is_combo"]], df[~df["is_combo"]]
lotteria = ui.site_color(chain)          # màu của chuỗi đang xem

ui.kpi_tiles([
    dict(label="Số món", value=ui.num(len(df)), sub=f"{df['menu_group'].nunique()} nhóm món"),
    dict(label="Combo / set", value=ui.num(len(combo)), sub=f"{ui.pct(100 * len(combo) / max(len(df), 1), 0)} thực đơn"),
    dict(label="Giá trung vị – món lẻ", value=ui.vnd(single["price_vnd"].median())),
    dict(label="Giá trung vị – combo", value=ui.vnd(combo["price_vnd"].median())),
])

with ui.card(stripe=ui.site_color(chain)):
    ui.card_title(f"Thực đơn {chain}", f"{len(df)} món ở ngày đã chọn")
    imgs = q("select product_key, image_url from marts.dim_product_image where site = ?", ui.SITE_CODE[chain])
    board = df.merge(imgs, on="product_key", how="left").sort_values(["is_combo", "menu_group", "price_vnd"])
    board["site_name"] = chain
    board["meta"] = board["menu_group"].fillna("") + board["is_combo"].map({True: " · combo", False: ""})
    groups = [g for g in board["menu_group"].dropna().unique()]
    pick = st.pills("Nhóm món", ["Tất cả"] + groups, default="Tất cả", key="fnb_board_group",
                    label_visibility="collapsed")
    if pick and pick != "Tất cả":
        board = board[board["menu_group"] == pick]
    ui.product_cards(board, limit=60, show_site=False)

left, right = st.columns([3, 2], gap="medium")
with ui.card(parent=left, height="stretch"):
    ui.card_title("Khoảng giá theo nhóm món", "Thanh = từ thấp nhất đến cao nhất · chấm = trung vị (nghìn đồng)",
                  click="Bấm để lọc")
    g = (df.groupby("menu_group")["price_vnd"].agg(["min", "median", "max", "size"])
         .sort_values("median", ascending=False).reset_index())
    g["Thấp nhất"] = g["min"] / 1000
    g["khoảng"] = (g["max"] - g["min"]) / 1000
    g["Trung vị"] = g["median"] / 1000
    g["Cao nhất"] = g["max"] / 1000
    band = {"type": "bar", "stack": "range", "barWidth": 14}
    st_rg = ui.chart({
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
             "itemStyle": {"color": lotteria, "opacity": 0.3}, "selectedMode": "single", "cursor": "pointer",
             "select": {"itemStyle": {"opacity": 0.7}}},
            {"type": "scatter", "name": "Trung vị", "encode": {"x": "Trung vị", "y": "menu_group"},
             "symbolSize": 16, "itemStyle": {"color": lotteria}, "selectedMode": "single", "cursor": "pointer",
             "select": {"itemStyle": {"borderColor": ui.T("ink"), "borderWidth": 2}}},
        ],
    }, height=60 + 34 * len(g), alt=f"Khoảng giá và giá trung vị theo nhóm món {chain}",
        key=ui.dkey(f"fnb_range_{chain}"), on_select="rerun")

with ui.card(parent=right, height="stretch"):
    ui.card_title(f"Combo chiếm {ui.pct(100 * len(combo) / max(len(df), 1), 0)} thực đơn", "Cơ cấu thực đơn",
                  click="Bấm để lọc")
    mix = pd.DataFrame({"loai": ["Combo / set", "Món lẻ"], "n": [len(combo), len(single)]})
    dn = ui.donut(mix, "loai", "n", colors=[lotteria, ui.T("faint")], center_text=f"{len(df)} món")
    dn["series"][0].update({"selectedMode": "single", "selectedOffset": 10, "cursor": "pointer"})
    st_mix = ui.chart(dn, height=60 + 34 * len(g), alt="Tỉ trọng combo và món lẻ trong menu",
                      key=ui.dkey(f"fnb_mix_{chain}"), on_select="rerun")

# drill-down: nhóm món (biểu đồ khoảng giá) và / hoặc combo / món lẻ (biểu đồ tròn) vừa bấm
picks, chips, sub = [], [], df
i = ui.picked_index(st_rg)
if i is not None and i < len(g):
    sub = sub[sub["menu_group"] == g["menu_group"].iloc[i]]
    picks.append(f"nhóm {g['menu_group'].iloc[i].lower()}")
    chips.append((f"Nhóm {g['menu_group'].iloc[i].lower()}", f"fnb_range_{chain}"))
j = ui.picked_index(st_mix)
if j is not None:
    sub = sub[sub["is_combo"] == (j == 0)]
    picks.append("combo / set" if j == 0 else "món lẻ")
    chips.append(("Combo / set" if j == 0 else "Món lẻ", f"fnb_mix_{chain}"))
if picks:
    with ui.card(stripe=lotteria):
        ui.card_title(f"{ui.num(len(sub))} món · {' · '.join(picks)}", "Xếp theo giá tăng dần")
        ui.drill_chips(chips)
        cards = sub.merge(imgs, on="product_key", how="left").sort_values("price_vnd").assign(site_name=chain)
        cards["meta"] = cards["menu_group"].fillna("")
        ui.product_cards(cards, limit=24, show_site=False)

per = df[df["serves_people"].notna()].sort_values("price_per_person_vnd")
if not per.empty:
    with ui.card():
        ui.card_title("Giá mỗi người của combo nhóm", "Combo có ghi khẩu phần (“2 NGƯỜI”…) – giá chia theo số người")
        per = per.assign(ten=per["product_name"] + " · " + per["serving_text"])
        per["Giá / người (đ)"] = per["price_per_person_vnd"].round(-2)
        ui.chart({
            "dataset": {"source": per[["ten", "Giá / người (đ)"]]},
            "grid": {"left": 8, "right": 56, "top": 8, "bottom": 8, "containLabel": True},
            "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
            "xAxis": {"type": "value"},
            "yAxis": {"type": "category", "axisTick": {"show": False}},
            "series": [{"type": "bar", "encode": {"x": "Giá / người (đ)", "y": "ten"}, "itemStyle": {"color": lotteria},
                        "name": "Giá / người (đ)", "label": {"show": True, "position": "right"}}],
        }, height=60 + 28 * len(per), alt="Giá mỗi người của các combo nhóm")

with ui.card():
    ui.card_title("Danh sách món", "Bảng đầy đủ, có thể tải Excel")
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

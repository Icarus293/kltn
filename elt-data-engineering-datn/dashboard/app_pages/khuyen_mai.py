"""Khuyến mãi: bậc giảm giá, nhóm hàng khuyến mãi nhiều, sản phẩm giảm sâu nhất."""

import pandas as pd
import streamlit as st

import ui
from data import q, selected_sites, selected_snapshot, snapshot_filter

ui.page_header("Khuyến mãi")

# ngày và siêu thị lấy từ bộ lọc chung ở thanh bên; nhóm hàng là bộ lọc riêng của trang
d = selected_snapshot()
cond, params = snapshot_filter(d)
df_all = q(f"select * from marts.mart_promotion t where {cond}", *params)
present = [s for s in ui.SITES if s in set(df_all["site_name"])]
sites = selected_sites(present)
with st.popover("Nhóm hàng", icon=":material/tune:"):
    groups = st.multiselect("Nhóm hàng", sorted(df_all["category_name"].unique()), placeholder="Tất cả",
                            key="promo_groups")

df = df_all[df_all["site_name"].isin(sites)]
if groups:
    df = df[df["category_name"].isin(groups)]
if df.empty:
    st.info("Không có sản phẩm giảm giá phù hợp bộ lọc.", icon=":material/info:")
    st.stop()

ui.kpi_tiles([
    dict(label="Sản phẩm đang giảm giá", value=ui.num(len(df)), sub=f"{len(sites)} siêu thị / chuỗi"),
    dict(label="Mức giảm trung bình", value=ui.pct(df["discount_pct"].mean()),
         sub=f"trung vị {ui.pct(df['discount_pct'].median())}"),
    dict(label="Giảm từ 50%", value=ui.num((df["discount_pct"] >= 50).sum()),
         sub=f"{ui.pct(100 * (df['discount_pct'] >= 50).mean(), 1)} số sản phẩm khuyến mãi"),
    dict(label="Bắt đầu khuyến mãi", value=ui.num((df["promo_change_type"] == "bat_dau_khuyen_mai").sum()),
         sub="so với lần thu thập trước của chính sản phẩm"),
])

left, right = st.columns([2, 3], gap="medium")
with ui.card(parent=left, height="stretch"):
    tier = df.groupby("discount_tier").size().reset_index(name="n")
    tier["tier"] = "Giảm " + tier["discount_tier"].str[3:]
    mt = tier.loc[tier["n"].idxmax()]
    ui.card_title(f"{ui.pct(100 * mt.n / tier['n'].sum(), 0)} sản phẩm khuyến mãi ở mức {mt.tier.lower()}",
                  "Cơ cấu sản phẩm đang giảm giá theo mức giảm", click="Bấm để lọc")
    dn = ui.donut(tier[["tier", "n"]], "tier", "n", colors=ui.ordinal_colors(), center_text=ui.num(len(df)))
    dn["series"][0].update({"selectedMode": "single", "selectedOffset": 10, "cursor": "pointer"})
    st_tier = ui.chart(dn, height=380, alt="Tỉ trọng sản phẩm theo bậc giảm giá", key=ui.dkey("km_tier"),
                       on_select="rerun")

with ui.card(parent=right, height="stretch"):
    g = df.pivot_table(index="category_name", columns="site_name", values="product_key", aggfunc="count",
                       fill_value=0)
    g = g.loc[g.sum(axis=1).sort_values(ascending=False).index].head(12).reset_index()
    ui.card_title(f"{g.iloc[0]['category_name']} có nhiều sản phẩm đang giảm giá nhất",
                  "Số sản phẩm đang giảm giá theo nhóm hàng (12 nhóm nhiều nhất), cột chồng theo siêu thị",
                  click="Bấm để lọc")
    cols = [s for s in ui.SITES if s in g.columns]
    hb = ui.hbar_sites(g, "category_name", cols, stack=True)
    for se in hb["series"]:
        se.update({"selectedMode": "single", "cursor": "pointer",
                   "select": {"itemStyle": {"borderColor": ui.T("ink"), "borderWidth": 2}}})
    st_cat = ui.chart(hb, height=380, alt="Nhóm hàng có nhiều sản phẩm giảm giá nhất", key=ui.dkey("km_cat"),
                      on_select="rerun")

# drill-down: phần vừa bấm ở 2 biểu đồ trên lọc danh sách sản phẩm bên dưới (chip ✕ để bỏ chọn)
pick, chips, drill = [], [], df
i = ui.picked_index(st_tier)
if i is not None and i < len(tier):
    drill = drill[drill["discount_tier"] == tier["discount_tier"].iloc[i]]
    pick.append(tier["tier"].iloc[i].lower())
    chips.append((tier["tier"].iloc[i], "km_tier"))
sel = (st_cat or {}).get("selection", {}).get("selected") or []
if sel and sel[0].get("data_indices"):
    c_name, s_name = g["category_name"].iloc[int(sel[0]["data_indices"][0])], sel[0].get("series_name")
    drill = drill[(drill["category_name"] == c_name) & (drill["site_name"] == s_name)]
    pick.append(f"{c_name.lower()} tại {s_name}")
    chips.append((f"{c_name} tại {s_name}", "km_cat"))

with ui.card():
    top = drill.sort_values(["discount_pct", "discount_vnd"], ascending=False).head(50)
    if pick:
        ui.card_title(f"{ui.num(len(drill))} sản phẩm {' · '.join(pick)}",
                      "Thẻ: sản phẩm giảm sâu nhất có ảnh · bảng: 50 sản phẩm có % giảm cao nhất")
        ui.drill_chips(chips)
        if drill.empty:
            st.info("Không có sản phẩm nào khớp cả hai phần đang chọn – bỏ bớt một chip ở trên.",
                    icon=":material/info:")
            st.stop()
    else:
        ui.card_title(f"Giảm sâu nhất: {ui.pct(top['discount_pct'].iloc[0], 0)} – {top['product_name'].iloc[0]} "
                      f"({top['site_name'].iloc[0]})", "Thẻ: 10 sản phẩm giảm sâu nhất có ảnh · bảng: 50 sản phẩm có % "
                      "giảm cao nhất")
    imgs = q("select product_key, image_url from marts.dim_product_image")
    withimg = (drill.sort_values(["discount_pct", "discount_vnd"], ascending=False).merge(imgs, on="product_key")
               .drop_duplicates("product_name"))
    ui.product_cards(withimg.assign(meta=withimg["category_name"]), limit=10)
    st.dataframe(
        ui.fmt_table(top[["product_name", "site_name", "category_name", "list_price_vnd", "price_vnd", "discount_pct",
                          "is_flash_sale", "promo_start_date", "promo_snapshots", "product_url"]],
                     money=["list_price_vnd", "price_vnd"]),
        hide_index=True, alt="Danh sách sản phẩm giảm giá sâu nhất",
        column_config={
            "product_name": st.column_config.TextColumn("Sản phẩm", width="large"),
            "site_name": "Siêu thị", "category_name": "Nhóm",
            "list_price_vnd": "Giá gốc", "price_vnd": "Giá bán",
            "discount_pct": st.column_config.ProgressColumn("Giảm", format="%.0f%%", min_value=0, max_value=100),
            "is_flash_sale": st.column_config.CheckboxColumn("Flash sale"),
            "promo_start_date": st.column_config.DateColumn("Giảm từ", format="DD/MM"),
            "promo_snapshots": st.column_config.NumberColumn("Số ngày", help="Số lần thu thập liên tiếp còn giảm giá"),
            "product_url": st.column_config.LinkColumn("Link", display_text="Mở"),
        })
    ui.excel_button(df.sort_values(["discount_pct", "discount_vnd"], ascending=False), "Sản phẩm khuyến mãi", {
        "snapshot_date": "Ngày", "site_name": "Siêu thị", "product_name": "Sản phẩm", "category_name": "Nhóm hàng",
        "list_price_vnd": "Giá gốc (đ)", "price_vnd": "Giá bán (đ)", "discount_vnd": "Giảm (đ)",
        "discount_pct": "Giảm (%)", "is_flash_sale": "Flash sale", "promo_start_date": "Giảm từ ngày",
        "promo_snapshots": "Số lần còn giảm", "product_url": "Link"},
        note=f"Toàn bộ {len(df)} sản phẩm đang giảm giá theo bộ lọc (màn hình chỉ hiện 50 sản phẩm giảm sâu nhất)")

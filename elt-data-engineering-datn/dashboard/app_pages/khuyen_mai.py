"""Khuyến mãi: bậc giảm giá, nhóm hàng khuyến mãi nhiều, sản phẩm giảm sâu nhất."""

import pandas as pd
import streamlit as st

import ui
from data import q, selected_sites, selected_snapshot, snapshot_filter

ui.page_header("Khuyến mãi", ":material/sell:")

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
st.caption("Đang lọc: " + ", ".join(sites) + (" · " + ", ".join(groups) if groups else " · mọi nhóm hàng"))
if df.empty:
    st.info("Không có sản phẩm giảm giá phù hợp bộ lọc.", icon=":material/info:")
    st.stop()

with st.grid(4, gap="medium"):
    st.metric("Đang giảm giá", ui.num(len(df)), icon=":material/sell:", border=True, height="stretch")
    st.metric("Mức giảm trung bình", ui.pct(df["discount_pct"].mean()), icon=":material/percent:", border=True,
              height="stretch")
    st.metric("Giảm từ 50%", ui.num((df["discount_pct"] >= 50).sum()), icon=":material/local_fire_department:",
              border=True, height="stretch")
    st.metric("Bắt đầu khuyến mãi", ui.num((df["promo_change_type"] == "bat_dau_khuyen_mai").sum()),
              icon=":material/new_releases:", border=True, height="stretch",
              help="So với lần thu thập trước của chính sản phẩm")

left, right = st.columns([2, 3], gap="medium")
with left.container(border=True, height="stretch"):
    ui.card_title("Bậc giảm giá", "Tỉ trọng sản phẩm theo mức giảm", ":material/donut_large:")
    tier = df.groupby("discount_tier").size().reset_index(name="n")
    tier["tier"] = "Giảm " + tier["discount_tier"].str[3:]
    st.echarts_chart(ui.donut(tier[["tier", "n"]], "tier", "n", colors=ui.ordinal_colors(),
                              center_text=ui.num(len(df))), height=380,
                     alt="Tỉ trọng sản phẩm theo bậc giảm giá")

with right.container(border=True, height="stretch"):
    ui.card_title("Nhóm hàng khuyến mãi nhiều nhất", "Số sản phẩm đang giảm giá, xếp theo tổng",
                  ":material/leaderboard:")
    g = df.pivot_table(index="category_name", columns="site_name", values="product_key", aggfunc="count",
                       fill_value=0)
    g = g.loc[g.sum(axis=1).sort_values(ascending=False).index].head(12).reset_index()
    cols = [s for s in ui.SITES if s in g.columns]
    st.echarts_chart(ui.hbar_sites(g, "category_name", cols, formatter="%,d", stack=True),
                     height=380, alt="Nhóm hàng có nhiều sản phẩm giảm giá nhất")

with st.container(border=True):
    ui.card_title("Giảm sâu nhất", "50 sản phẩm có % giảm cao nhất – bấm “Mở” để xem trên website",
                  ":material/trending_down:")
    top = df.sort_values(["discount_pct", "discount_vnd"], ascending=False).head(50)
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

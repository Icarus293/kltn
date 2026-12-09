"""Tổng quan: KPI có xu hướng theo ngày, thẻ từng website, cơ cấu sản phẩm, mức giảm giá, bản đồ nhiệt khuyến mãi."""

import pandas as pd
import streamlit as st

import ui
from data import LATEST, q, selected_sites, selected_snapshot, site_dates, snapshot_dates, snapshot_filter

ui.page_header("Tổng quan thị trường", ":material/dashboard:")

dates = snapshot_dates()
d, prev = dates[0], (dates[1] if len(dates) > 1 else None)
vs = f"so với {prev:%d/%m}" if prev else None

daily = q("""
    select snapshot_date, count(*) as n, avg(is_discounted::int) * 100 as disc,
           count(*) filter (where price_change_type in ('tang_gia', 'giam_gia')) as changed,
           count(*) filter (where is_discounted) as n_disc
    from marts.fct_price_daily group by 1 order by 1""")
menu_daily = q("select snapshot_date, count(*) as n from marts.mart_fnb_menu group by 1 order by 1")
t, p = daily.iloc[-1], (daily.iloc[-2] if len(daily) > 1 else None)

# ---------------------------------------------------------------- KPI
with st.grid(4, gap="medium"):
    st.metric("Sản phẩm siêu thị", ui.num(t.n), ui.delta(t.n - p.n) if p is not None else None,
              delta_description=vs, icon=":material/inventory_2:", border=True, height="stretch",
              chart_data=daily["n"], chart_type="area", delta_color="off",
              help="Số sản phẩm khác nhau thu thập được trong ngày (đã loại trùng danh mục)")
    st.metric("Đang giảm giá", ui.pct(t.disc), ui.delta(t.disc - p.disc, 1, " điểm %") if p is not None else None,
              delta_description=vs, icon=":material/sell:", border=True, height="stretch",
              chart_data=daily["disc"], chart_type="area")
    st.metric("Sản phẩm đổi giá", ui.num(t.changed), icon=":material/swap_vert:", border=True, height="stretch",
              chart_data=daily["changed"], chart_type="bar", delta=None,
              help="Tăng hoặc giảm giá so với lần thu thập trước của chính sản phẩm")
    st.metric("Món chuỗi F&B", ui.num(menu_daily["n"].iloc[-1]), icon=":material/lunch_dining:", border=True,
              height="stretch", chart_data=menu_daily["n"], chart_type="area", delta_color="off")
sd = site_dates()
st.caption("Thẻ KPI: ngày **" + f"{d:%d/%m/%Y}" + f"** · có **{len(dates)}** ngày dữ liệu (sparkline = xu hướng theo ngày). "
           "Các phần dưới: lần thu thập mới nhất của mỗi website – "
           + " · ".join(f"{r.site_name} {r.d:%d/%m}" for r in sd.itertuples()))
# phần dưới theo bộ lọc chung (thanh bên): ngày dữ liệu + siêu thị
SNAP = selected_snapshot()
LCOND, LPAR = snapshot_filter(SNAP, "f")
CHOSEN = selected_sites(ui.SITES)
if SNAP != LATEST:
    st.caption(f":material/filter_alt: Đang xem ngày **{SNAP:%d/%m/%Y}** theo bộ lọc chung.")

# ---------------------------------------------------------------- thẻ từng website
by_site = q(f"""
    select s.site_name, count(*) as n, avg(f.is_discounted::int) * 100 as disc,
           count(*) filter (where f.is_flash_sale) as flash, count(distinct f.category_group) as groups
    from marts.fct_price_daily f join marts.dim_site s using (site)
    where {LCOND} group by 1""", *LPAR).set_index("site_name")
by_site = by_site[by_site.index.isin(CHOSEN)]
menu = q("""select m.*, s.site_name from marts.mart_fnb_menu m join marts.dim_site s using (site)
             where m.snapshot_date = (select max(snapshot_date) from marts.mart_fnb_menu where site = m.site)""")

grid = st.grid(3, gap="medium", min_column_width=300)
for site in [s for s in CHOSEN if s in by_site.index or s in set(menu["site_name"])]:
    with grid.container(border=True, height="stretch"):
        st.markdown(f"{ui.SITE_ICONS[site]} **{site}**")
        a, b, c = st.columns(3)
        if site in by_site.index:
            r = by_site.loc[site]
            a.metric("Sản phẩm", ui.num(r.n))
            b.metric("Giảm giá", ui.pct(r.disc, 0))
            c.metric("Nhóm hàng", int(r.groups))
        else:
            m = menu[menu["site_name"] == site]
            a.metric("Món", ui.num(len(m)))
            b.metric("Combo", ui.num(int(m["is_combo"].sum())))
            c.metric("Giá giữa", ui.num(m["price_vnd"].median() / 1000) + "k" if len(m) else "–")

st.space("small")

# ---------------------------------------------------------------- nhóm hàng + mức giảm
cmp_ = q(f"""select category_name, site_name, product_count, discounted_count, discounted_share_pct, sort_order
            from marts.mart_category_compare f where {LCOND} order by sort_order""", *LPAR)
cmp_ = cmp_[cmp_["site_name"].isin(CHOSEN)]
left, right = st.columns([3, 2], gap="medium")

with left.container(border=True, height="stretch"):
    ui.card_title("Số sản phẩm theo nhóm hàng", "Độ rộng chủng loại của từng siêu thị", ":material/category:")
    wide = (cmp_.pivot_table(index=["sort_order", "category_name"], columns="site_name", values="product_count")
            .reset_index().drop(columns="sort_order"))
    sites = [s for s in ui.SITES if s in wide.columns]
    st.echarts_chart(ui.hbar_sites(wide, "category_name", sites), height=60 + 26 * len(wide),
                     alt="Số sản phẩm theo nhóm hàng của từng siêu thị")

with right.container(border=True, height="stretch"):
    ui.card_title("Mức giảm giá đang áp dụng", "Sản phẩm đang khuyến mãi của các siêu thị", ":material/percent:")
    promo = q(f"select discount_tier, site_name, count(*) as n from marts.mart_promotion f where {LCOND} "
              "group by 1, 2 order by 1", *LPAR)
    promo = promo[promo["site_name"].isin(CHOSEN)].groupby("discount_tier", as_index=False)["n"].sum()
    promo["tier"] = promo["discount_tier"].str[3:].map(lambda s: "Giảm " + s)
    st.echarts_chart(ui.donut(promo[["tier", "n"]], "tier", "n", colors=ui.ordinal_colors(),
                              center_text=ui.num(promo["n"].sum()) + "\nsản phẩm"),
                     height=300, alt="Phần lớn sản phẩm khuyến mãi giảm 10–29%")
    top = q(f"""select product_name, site_name, discount_pct from marts.mart_promotion f
               where {LCOND} order by discount_pct desc, discount_vnd desc limit 200""", *LPAR)
    top = top[top["site_name"].isin(CHOSEN)].head(6)
    st.markdown("**Giảm sâu nhất hôm nay**")
    st.dataframe(top, hide_index=True, alt="Sáu sản phẩm giảm giá sâu nhất",
                 column_config={
                     "product_name": st.column_config.TextColumn("Sản phẩm", width="medium"),
                     "site_name": st.column_config.TextColumn("Siêu thị", width="small"),
                     "discount_pct": st.column_config.ProgressColumn("Giảm", format="%.0f%%", min_value=0,
                                                                     max_value=100, width="small"),
                 })

# ---------------------------------------------------------------- bản đồ nhiệt khuyến mãi
with st.container(border=True):
    ui.card_title("Bản đồ khuyến mãi", "% sản phẩm đang giảm giá theo nhóm hàng và siêu thị – ô càng đậm càng nhiều "
                  "khuyến mãi", ":material/grid_view:")
    hm = cmp_.copy()
    hm["label"] = hm["discounted_share_pct"].map(lambda v: ui.pct(v, 0))
    order = hm.drop_duplicates("category_name").sort_values("sort_order")["category_name"].tolist()
    st.echarts_chart({
        "dataset": {"source": hm[["category_name", "site_name", "discounted_share_pct", "label", "product_count"]]},
        "tooltip": {"formatter": "{@category_name} · {@site_name}<br/>Đang giảm giá: {@label} "
                                 "({@product_count} sản phẩm)"},
        "grid": {"left": 8, "right": 8, "top": 8, "bottom": 56, "containLabel": True},
        "xAxis": {"type": "category", "data": order, "axisLabel": {"interval": 0, "rotate": 30},
                  "splitArea": {"show": True}},
        "yAxis": {"type": "category", "data": [s for s in ui.SITES if s in set(hm["site_name"])],
                  "splitArea": {"show": True}},
        "visualMap": {"min": 0, "max": float(max(hm["discounted_share_pct"].max(), 1)), "calculable": True,
                      "orient": "horizontal", "left": "center", "bottom": 0, "itemHeight": 260,
                      "inRange": {"color": ui.sequential_colors()}, "dimension": 2, "text": ["nhiều", "ít"]},
        "series": [{"type": "heatmap", "encode": {"x": "category_name", "y": "site_name"},
                    "label": {"show": True, "formatter": "{@label}"},
                    "itemStyle": {"borderWidth": 2, "borderColor": "transparent", "borderRadius": 6},
                    "emphasis": {"itemStyle": {"shadowBlur": 8}}}],
    }, height=140 + 44 * hm["site_name"].nunique(), alt="Tỉ lệ sản phẩm đang giảm giá theo nhóm hàng và siêu thị")

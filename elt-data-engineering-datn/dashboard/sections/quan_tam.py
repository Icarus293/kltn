"""Mức độ quan tâm của khách (mart_product_interest, chỉ Lotte Mart): lượt xem mỗi ngày từ bộ đếm lượt xem công khai.

Lượt xem là chỉ báo QUAN TÂM, không phải doanh số; là số của toàn web Lotte Mart.
"""

import pandas as pd
import streamlit as st

import ui
from data import q
from sections.hh_common import ref_date

_TIERS = [(-1, 0, "Không giảm"), (0, 10, "Giảm dưới 10%"), (10, 30, "Giảm 10–29%"), (30, 50, "Giảm 30–49%"),
          (50, 101, "Giảm từ 50%")]


def render():
    d = ref_date("mart_product_interest")
    if d is None:
        return
    days = st.segmented_control("Khoảng thời gian", [7, 14], default=7, required=True, key="qt_days",
                                format_func=lambda n: f"{n} lần thu thập đến ngày chọn")
    daily = q("""select snapshot_date, sum(views_per_day) as views, count(views_per_day) as n
                 from marts.mart_product_interest where views_per_day is not null and snapshot_date <= ?
                 group by 1 order by 1""", d)
    if daily.empty:
        st.info("Cần ít nhất 2 ngày thu thập để tính lượt xem.", icon=":material/info:")
        return
    p = q("""with last as (select distinct snapshot_date as d from marts.mart_product_interest
                           where snapshot_date <= ? order by d desc limit ?)
             select i.product_key, any_value(p.product_name) as product_name, any_value(p.product_url) as product_url,
                    any_value(c.category_name) as category_name,
                    avg(i.views_per_day) as views_per_day, arg_max(i.view_count, i.snapshot_date) as view_count,
                    arg_max(i.price_vnd, i.snapshot_date) as price_vnd,
                    arg_max(i.discount_pct, i.snapshot_date) as discount_pct,
                    avg(i.discount_pct) as avg_discount,
                    arg_max(i.rating, i.snapshot_date) as rating, arg_max(i.rating_count, i.snapshot_date) as rating_count
             from marts.mart_product_interest i join last on last.d = i.snapshot_date
             join marts.dim_product p using (product_key)
             join marts.dim_category c on c.category_group = i.category_group
             where i.views_per_day is not null
             group by 1""", d, days)
    num_cols = ["views_per_day", "view_count", "price_vnd", "discount_pct", "avg_discount", "rating", "rating_count"]
    p[num_cols] = p[num_cols].apply(pd.to_numeric, errors="coerce")     # Decimal của DuckDB -> số
    p = p.sort_values("views_per_day", ascending=False)
    disc = p[p["avg_discount"] > 0]["views_per_day"].median()
    nodisc = p[p["avg_discount"] == 0]["views_per_day"].median()
    top = p.iloc[0]

    ui.kpi_tiles([
        dict(label="Lượt xem mỗi ngày", value=ui.num(daily["views"].iloc[-1]),
             sub=f"toàn bộ {ui.num(daily['n'].iloc[-1])} sản phẩm Lotte Mart, ngày "
                 f"{pd.to_datetime(daily['snapshot_date'].iloc[-1]):%d/%m}",
             spark=daily["views"].tolist(), color=ui.site_color("Lotte Mart")),
        dict(label="Được xem nhiều nhất", value=f"{ui.num(top.views_per_day, 0)} lượt/ngày",
             sub=ui.esc(top.product_name)),
        dict(label="Trung vị – đang giảm giá", value=f"{ui.num(disc, 1)} lượt/ngày",
             sub=f"không giảm giá: {ui.num(nodisc, 1)} lượt/ngày"),
        dict(label="Sản phẩm có lượt xem", value=ui.num(len(p)), sub=f"trung bình {days} lần thu thập đến {d:%d/%m}"),
    ])
    st.caption("Lượt xem/ngày = sai phân bộ đếm cộng dồn giữa hai lần thu thập. Chỉ báo quan tâm, không phải doanh số.")

    left, right = st.columns(2, gap="medium")
    with ui.card(parent=left, height="stretch"):
        p["tier"] = pd.cut(p["avg_discount"], [t[0] for t in _TIERS] + [101], labels=[t[2] for t in _TIERS])
        tier = (p.groupby("tier", observed=True)["views_per_day"].agg(["median", "size"]).reset_index()
                .rename(columns={"median": "views", "size": "n"}))
        tier["tip"] = tier.apply(lambda r: f"{r.tier}: trung vị {ui.num(r.views, 1)} lượt/ngày "
                                           f"({ui.num(r.n)} sản phẩm)", axis=1)
        best = tier.loc[tier["views"].idxmax()]
        ui.card_title(f"Nhóm \"{best.tier.lower()}\" được xem nhiều nhất",
                      "Trung vị lượt xem/ngày theo mức giảm giá")
        ui.chart({
            "grid": {"left": 8, "right": 16, "top": 16, "bottom": 8, "containLabel": True},
            "tooltip": {"trigger": "item"},
            "xAxis": {"type": "category", "data": tier["tier"].astype(str).tolist(), "axisTick": {"show": False}},
            "yAxis": {"type": "value"},
            "series": [{"type": "bar", "barWidth": "50%",
                        "itemStyle": {"color": ui.site_color("Lotte Mart"), "borderRadius": [4, 4, 0, 0]},
                        "data": [ui.vn_item(round(float(r.views), 1), ui.num(r.views, 1), r.tip,
                                            label={"show": True, "position": "top"})
                                 for r in tier.itertuples()]}],
        }, height=320, alt="Lượt xem theo mức giảm giá")

    with ui.card(parent=right, height="stretch"):
        g = (p.groupby("category_name")["views_per_day"].agg(["median", "size"]).reset_index()
             .query("size >= 20").sort_values("median", ascending=False))
        ui.card_title(f"{g['category_name'].iloc[0]} thu hút nhiều lượt xem nhất mỗi sản phẩm",
                      "Trung vị lượt xem/ngày · nhóm ≥ 20 sản phẩm")
        ui.chart({
            "grid": {"left": 8, "right": 32, "top": 8, "bottom": 8, "containLabel": True},
            "tooltip": {"trigger": "item"},
            "xAxis": {"type": "value"},
            "yAxis": {"type": "category", "inverse": True, "axisTick": {"show": False},
                      "data": g["category_name"].tolist()},
            "series": [{"type": "bar", "itemStyle": {"color": ui.site_color("Lotte Mart"), "borderRadius": [0, 3, 3, 0]},
                        "data": [ui.vn_item(round(float(r.median), 1), ui.num(r.median, 1),
                                            f"{r.category_name}: {ui.num(r.median, 1)} lượt/ngày ({ui.num(r.size)} sản phẩm)",
                                            label={"show": True, "position": "right"})
                                 for r in g.itertuples()]}],
        }, height=max(320, 60 + 24 * len(g)), alt="Lượt xem theo nhóm hàng")

    with ui.card():
        ui.card_title(f"Được quan tâm nhất: {top.product_name} ({ui.num(top.views_per_day, 0)} lượt xem/ngày)",
                      f"Top 50 · trung bình {days} lần thu thập đến {d:%d/%m}")
        imgs = q("select product_key, image_url from marts.dim_product_image")
        ui.product_cards(p.merge(imgs, on="product_key").assign(site_name="Lotte Mart", meta=lambda x: x["views_per_day"]
                         .map(lambda v: f"{ui.num(v, 0)} lượt xem/ngày")), limit=10)
        cols = ["product_name", "category_name", "views_per_day", "view_count", "price_vnd", "discount_pct",
                "rating", "rating_count", "product_url"]
        st.dataframe(ui.fmt_table(p[cols].head(50), money=["price_vnd"]), hide_index=True,
                     alt="Sản phẩm được xem nhiều nhất",
                     column_config={
                         "product_name": st.column_config.TextColumn("Sản phẩm", width="large"),
                         "category_name": "Nhóm",
                         "views_per_day": st.column_config.NumberColumn("Lượt xem/ngày", format="%.0f"),
                         "view_count": st.column_config.NumberColumn("Tổng lượt xem", format="localized"),
                         "price_vnd": "Giá bán",
                         "discount_pct": st.column_config.NumberColumn("Giảm", format="%.0f%%"),
                         "rating": st.column_config.NumberColumn("Đánh giá", format="%.1f ★"),
                         "rating_count": st.column_config.NumberColumn("Số đánh giá", format="%d"),
                         "product_url": st.column_config.LinkColumn("Link", display_text="Mở")})
        ui.excel_button(p[cols], "Mức độ quan tâm Lotte Mart", {
            "product_name": "Sản phẩm", "category_name": "Nhóm hàng", "views_per_day": "Lượt xem/ngày",
            "view_count": "Tổng lượt xem", "price_vnd": "Giá bán (đ)", "discount_pct": "Giảm (%)",
            "rating": "Đánh giá", "rating_count": "Số đánh giá", "product_url": "Link"},
            note=f"Trung bình {days} lần thu thập đến {d:%d/%m}; lượt xem là của toàn web Lotte Mart")

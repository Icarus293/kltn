"""Nguồn cung thay thế khi hết hàng (mart_stock_alternatives) – kết hợp tình trạng hết hàng với ghép cùng sản phẩm
giữa các siêu thị (mart_product_match, độ chính xác ≈ 88%): sản phẩm đang hết ở một siêu thị thì siêu thị nào khác
còn bán, đơn giá chênh lệch bao nhiêu."""

import pandas as pd
import streamlit as st

import ui
from data import SHORT_NAME, q


def render(d, sites: list[str]):
    alt = q("""
        select a.*, x.site_name, y.site_name as alt_site_name, p.product_name, p.product_url,
               ap.product_name as alt_product_name, ap.product_url as alt_product_url, c.category_name
        from marts.mart_stock_alternatives a
        join marts.dim_site x on x.site = a.site join marts.dim_site y on y.site = a.alt_site
        join marts.dim_product p on p.product_key = a.product_key
        join marts.dim_product ap on ap.product_key = a.alt_product_key
        join marts.dim_category c on c.category_group = a.category_group
        where a.snapshot_date = ?""", d)
    alt = alt[alt["site_name"].isin(sites)]
    ui.section("Nguồn cung thay thế khi hết hàng", "Cùng sản phẩm còn bán tại siêu thị khác · ghép theo tên và quy cách")
    if alt.empty:
        st.info(f"Ngày {d:%d/%m/%Y} không có sản phẩm hết hàng nào có nguồn thay thế.", icon=":material/info:")
        return
    for c in ["price_vnd", "alt_price_vnd", "price_diff_pct", "oos_streak"]:
        alt[c] = pd.to_numeric(alt[c], errors="coerce")

    best = alt[alt["alt_rank"] == 1].copy()
    n_alt = alt.groupby("product_key")["alt_site"].nunique()
    best["n_alt"] = best["product_key"].map(n_alt).astype(int)
    new = best[best["stock_change"] == "vua_het"]
    ui.kpi_tiles([
        dict(label="Sản phẩm hết hàng có nguồn thay thế", value=ui.num(len(best)), sub=f"ngày {d:%d/%m}"),
        dict(label="Trong đó: mới hết hàng", value=ui.num(len(new)), sub="so với lần thu thập trước"),
        dict(label="Chênh lệch đơn giá (trung vị)", value=ui.pct(best["price_diff_pct"].median(), 1, sign=True),
             sub="nguồn rẻ nhất so với nơi hết hàng"),
        dict(label="Có nguồn thay thế rẻ hơn", value=ui.pct(100 * (best["price_diff_pct"] < 0).mean(), 0),
             sub="% sản phẩm"),
    ])

    left, right = st.columns([2, 3], gap="medium")
    with ui.card(parent=left, height="stretch"):
        m = alt.groupby(["site_name", "alt_site_name"])["product_key"].nunique().reset_index(name="n")
        top = m.loc[m["n"].idxmax()]
        ui.card_title(f"{top.alt_site_name} là nguồn thay thế lớn nhất khi {top.site_name} hết hàng ({ui.num(top.n)} sản phẩm)",
                      f"Số sản phẩm · {d:%d/%m}")
        rows = [s for s in ui.SITES if s in set(m["site_name"])]
        cols = [s for s in ui.SITES if s in set(m["alt_site_name"])]
        ui.chart({
            "tooltip": {"trigger": "item"},
            "grid": {"left": 24, "right": 8, "top": 40, "bottom": 8, "containLabel": True},
            "xAxis": {"type": "category", "data": [SHORT_NAME.get(s, s) for s in cols], "position": "top",
                      "name": "Còn bán tại", "nameLocation": "middle", "nameGap": 26, "axisTick": {"show": False},
                      "axisLabel": {"interval": 0}},
            "yAxis": {"type": "category", "data": [SHORT_NAME.get(s, s) for s in rows], "inverse": True,
                      "name": "Hết hàng tại", "nameLocation": "middle", "nameGap": 62, "axisTick": {"show": False}},
            "visualMap": {"show": False, "min": 0, "max": int(m["n"].max()), "inRange": {"color": ui.sequential_colors()}},
            "series": [{"type": "heatmap", "label": {"show": True},
                        "itemStyle": {"borderWidth": 2, "borderColor": ui.T("card"), "borderRadius": 4},
                        "data": [{"value": [cols.index(r.alt_site_name), rows.index(r.site_name), int(r.n)],
                                  "tooltip": {"formatter": f"{r.site_name} hết hàng, {r.alt_site_name} còn bán: "
                                                           f"{ui.num(r.n)} sản phẩm"}}
                                 for r in m.itertuples()]}],
        }, height=110 + 52 * len(rows), alt="Ma trận siêu thị hết hàng và siêu thị còn bán")

    with ui.card(parent=right, height="stretch"):
        g = best.groupby("category_name").size().sort_values(ascending=False).head(10).reset_index(name="n")
        ui.card_title(f"{g['category_name'].iloc[0]} có nhiều sản phẩm có nguồn thay thế nhất",
                      f"Số sản phẩm theo nhóm hàng · top 10 · {d:%d/%m}")
        ui.chart({
            "grid": {"left": 8, "right": 32, "top": 8, "bottom": 8, "containLabel": True},
            "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
            "xAxis": {"type": "value", "minInterval": 1},
            "yAxis": {"type": "category", "inverse": True, "axisTick": {"show": False}, "data": g["category_name"].tolist()},
            "series": [{"type": "bar", "data": g["n"].tolist(), "label": {"show": True, "position": "right"},
                        "itemStyle": {"color": ui.T("ink"), "borderRadius": [0, 3, 3, 0]}}],
        }, height=max(300, 60 + 28 * len(g)), alt="Sản phẩm hết hàng có nơi khác bán theo nhóm hàng")

    with ui.card():
        kind = st.segmented_control("Danh sách", ["Mới hết hàng", "Đang hết hàng"], default="Mới hết hàng",
                                    required=True, key="tt_kind")
        lst = (new if kind == "Mới hết hàng" else best).sort_values(["price_diff_pct"])
        ui.card_title(f"{ui.num(len(lst))} sản phẩm {kind.lower()} có nguồn thay thế",
                      "Nguồn có đơn giá chuẩn thấp nhất · độ chính xác ghép ≈ 88%")
        cols = ["product_name", "site_name", "price_vnd", "alt_site_name", "alt_price_vnd", "price_diff_pct", "n_alt",
                "alt_product_url"]
        show = lst[cols].copy()
        show["price_diff_pct"] = show["price_diff_pct"].map(lambda v: ui.pct(v, 1, sign=True))   # −4,2% kiểu Việt
        st.dataframe(ui.fmt_table(show, money=["price_vnd", "alt_price_vnd"]), hide_index=True, height=380,
                     alt="Sản phẩm hết hàng và nơi còn bán",
                     column_config={
                         "product_name": st.column_config.TextColumn("Sản phẩm", width="medium"),
                         "site_name": "Siêu thị hết hàng",
                         "oos_since": st.column_config.DateColumn("Hết từ", format="DD/MM"),
                         "price_vnd": "Giá tại nơi hết", "alt_site_name": "Nguồn thay thế",
                         "alt_price_vnd": "Giá tại nguồn",
                         "price_diff_pct": st.column_config.TextColumn("Chênh lệch",
                                                                       help="Đơn giá chuẩn của nguồn so với nơi hết hàng"),
                         "n_alt": st.column_config.NumberColumn("Số nguồn", format="%d"),
                         "alt_product_url": st.column_config.LinkColumn("Link", display_text="Mở")})
        ui.excel_button(alt.sort_values(["product_name", "alt_rank"]), "Nguồn thay thế khi hết hàng", {
            "snapshot_date": "Ngày", "product_name": "Sản phẩm", "site_name": "Siêu thị hết hàng", "oos_since": "Hết từ ngày",
            "price_vnd": "Giá tại nơi hết (đ)", "alt_site_name": "Nơi thay thế", "alt_product_name": "Tên tại nơi thay thế",
            "alt_price_vnd": "Giá tại nơi thay thế (đ)", "price_diff_pct": "Chênh đơn giá (%)", "alt_rank": "Thứ tự theo giá",
            "alt_product_url": "Link nơi thay thế"}, note=f"Ngày {d:%d/%m/%Y}; mọi nơi còn bán của từng sản phẩm",
            key="x_tt")

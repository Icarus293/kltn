"""So giá CÙNG MỘT sản phẩm giữa các siêu thị (mart_product_match – ghép theo tên + quy cách)."""

import duckdb
import pandas as pd
import streamlit as st
import ui
from data import q, selected_sites


def render():
    try:
        df = q("""select m.*, c.category_name from marts.mart_product_match m
                  left join marts.dim_category c using (category_group)
                  where m.price_vnd is not null""")
    except duckdb.CatalogException:   # tệp DuckDB chưa có bảng ghép (chưa chạy lượt biến đổi mới)
        st.info("Chưa có dữ liệu ghép sản phẩm. Bảng `mart_product_match` sẽ có sau lượt biến đổi tiếp theo "
                "(DAG `crawl_fnb` hoặc `transform_only`).", icon=":material/hourglass_top:")
        return
    if df.empty:
        st.info("Chưa có dữ liệu ghép sản phẩm (model mart_product_match).", icon=":material/info:")
        return

    sites = selected_sites([s for s in ui.SUPERMARKETS if s in set(df["site_name"])])
    df = df[df["site_name"].isin(sites)]
    # mỗi nhóm, mỗi siêu thị lấy giá thấp nhất (hiếm khi một siêu thị có 2 sản phẩm trong cùng nhóm)
    g = (df.sort_values("price_vnd").groupby(["group_id", "site_name"], as_index=False)
         .agg(price=("price_vnd", "first"), name=("product_name", "first"), disc=("discount_pct", "first"),
              category=("category_name", "first"), sim=("best_similarity", "max")))
    g = g[g.groupby("group_id")["site_name"].transform("nunique") >= 2]
    if g.empty:
        st.info("Không có nhóm sản phẩm nào có mặt ở ít nhất 2 siêu thị đã chọn.", icon=":material/info:")
        return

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
    ui.kpi_tiles([
        dict(label="Sản phẩm so được", value=ui.num(g["group_id"].nunique()), sub="có ở ít nhất 2 siêu thị đang chọn"),
        dict(label="Chỉ số giá thấp nhất", value=best,
             sub=f"chỉ số {ui.num(by_site.loc[best, 'index'], 1)} (100 = trung vị của sản phẩm)"),
        dict(label="Chênh lệch trung vị", value=ui.pct(spread.median(), 0, sign=True),
             sub="nơi giá cao nhất so với nơi giá thấp nhất"),
        dict(label="Độ chính xác ghép sản phẩm", value="≈ 88%", sub="trên 140 cặp gán nhãn tay, ngưỡng 0,7"),
    ])

    left, right = st.columns([1, 1], gap="medium")
    with ui.card(parent=left, height="stretch"):
        ui.card_title(f"{best} có chỉ số giá thấp nhất trên cùng mặt hàng ({ui.num(by_site.loc[best, 'index'], 1)})",
                      "Trung vị của (giá tại siêu thị ÷ giá trung vị của sản phẩm) × 100 · dưới 100 = thấp hơn mặt bằng")
        data = by_site.reset_index()
        ui.chart({
            "tooltip": {"trigger": "axis"},
            "grid": {"left": 8, "right": 40, "top": 8, "bottom": 8, "containLabel": True},
            "xAxis": {"type": "value", "min": 90, "max": 110},
            "yAxis": {"type": "category", "data": data["site_name"].tolist(), "inverse": True},
            "series": [{"type": "bar", "barWidth": 18,
                        "data": [{"value": round(v, 1), "itemStyle": ui.site_style(s, borderRadius=4)}
                                 for s, v in zip(data["site_name"], data["index"])],
                        "label": {"show": True, "position": "right"},
                        "markLine": {"symbol": "none", "data": [{"xAxis": 100}], "label": {"formatter": "100"}}}],
        }, height=60 + 44 * len(data), alt="Chỉ số giá cùng mặt hàng theo siêu thị")
    with ui.card(parent=right, height="stretch"):
        top_c = data.sort_values("cheapest").iloc[-1]
        ui.card_title(f"{top_c.site_name} có giá thấp nhất ở {ui.pct(100 * top_c.cheapest, 0)} sản phẩm mình bán",
                      "Trong các sản phẩm siêu thị có bán (và cũng có ở siêu thị khác), tỉ lệ siêu thị đó có giá thấp nhất")
        ui.chart({
            "tooltip": {"trigger": "item"},
            "grid": {"left": 8, "right": 52, "top": 8, "bottom": 8, "containLabel": True},
            "xAxis": {"type": "value", "max": 100, "axisLabel": {"formatter": "{value}%"}},
            "yAxis": {"type": "category", "data": data["site_name"].tolist(), "inverse": True},
            "series": [{"type": "bar", "barWidth": 18,
                        "data": [ui.vn_item(round(100 * v, 1), ui.pct(100 * v, 1),
                                            f"{ui.esc(s)}: giá thấp nhất ở <b>{ui.pct(100 * v, 1)}</b> sản phẩm",
                                            itemStyle=ui.site_style(s, borderRadius=4))
                                 for s, v in zip(data["site_name"], data["cheapest"])],
                        "label": {"show": True, "position": "right"}}],
        }, height=60 + 44 * len(data), alt="Tỉ lệ sản phẩm siêu thị là nơi rẻ nhất")

    # ---------------------------------------------------------------- bảng sản phẩm
    with ui.card():
        ui.card_title("Bảng so giá từng sản phẩm", "Mỗi dòng một sản phẩm; ô trống = siêu thị không bán hoặc chưa ghép "
                      "được")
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
        out["Giá thấp nhất tại"] = wide.idxmin(axis=1)
        out["Chênh lệch"] = (wide.max(axis=1) / wide.min(axis=1) - 1) * 100
        out["Số siêu thị"] = wide.notna().sum(axis=1)
        if kw:
            out = out[out["Sản phẩm"].str.lower().str.contains(kw.lower().strip(), regex=False, na=False)]
        if cats:
            out = out[out["Nhóm hàng"].isin(cats)]
        out = out.sort_values(["Số siêu thị", "Sản phẩm"], ascending=[False, True])   # món bán ở nhiều nơi nhất lên trước
        st.dataframe(
            out, hide_index=True, alt="Bảng so giá cùng mặt hàng giữa các siêu thị",
            column_config={
                "Sản phẩm": st.column_config.TextColumn(width="large"),
                **{s: st.column_config.NumberColumn(s, format="localized") for s in wide.columns},
                "Chênh lệch": st.column_config.NumberColumn(format="%.0f%%",
                                                            help="Nơi giá cao nhất cao hơn nơi giá thấp nhất bao nhiêu %"),
            })
        ui.excel_button(out, "So giá cùng mặt hàng",
                        note="Giá các cột siêu thị: đồng (giá bán thấp nhất của sản phẩm trong nhóm ở siêu thị đó). "
                             "Ghép tự động, độ chính xác ước tính ~88% – kiểm tra lại trước khi dùng.")
        st.caption(f"{len(out):,} mặt hàng".replace(",", ".") + " · ghép tự động, khoảng 1/8 nhóm có thể ghép nhầm (khác hương vị, phiên bản)")

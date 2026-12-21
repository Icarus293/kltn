"""Biến động giá theo ngày: tăng / giảm theo nhóm hàng, phân bố mức thay đổi, lịch sử giá một sản phẩm."""

import pandas as pd
import streamlit as st
import ui
from data import q, snapshot_dates


def render():
    dates = snapshot_dates()
    if len(dates) < 2:
        st.info("Cần ít nhất 2 ngày dữ liệu để so sánh giá.", icon=":material/info:")
        return

    with st.container(horizontal=True, vertical_alignment="bottom", gap="medium"):
        d = st.selectbox("Ngày", dates[:-1], format_func=lambda x: x.strftime("%d/%m/%Y"), key="chg_date", width=180)
        present = q("""select distinct s.site_name from marts.fct_price_daily f join marts.dim_site s using (site)
                       where f.snapshot_date = ? and f.price_change_type <> 'moi_xuat_hien'""", d)["site_name"]
        options = [s for s in ui.SUPERMARKETS if s in set(present)] or ui.SUPERMARKETS[:1]
        site = st.segmented_control("Siêu thị", options, default=options[0], required=True, key="chg_site")

    f = q("""
        select f.*, p.product_name, p.product_url, c.category_name
        from marts.fct_price_daily f
        join marts.dim_product p using (product_key)
        join marts.dim_category c on c.category_group = f.category_group
        join marts.dim_site s on s.site = f.site
        where f.snapshot_date = ? and s.site_name = ?""", d, site)
    moved = moved_all = f[f["price_change_type"].isin(["tang_gia", "giam_gia"])]
    picks, chips = [], []                       # phần vừa bấm ở biểu đồ (drill-down) -> lọc bảng sản phẩm

    n_up = int((f["price_change_type"] == "tang_gia").sum())
    n_down = int((f["price_change_type"] == "giam_gia").sum())
    ui.kpi_tiles([
        dict(label="▲ Tăng giá", value=ui.num(n_up), sub=f"{ui.pct(100 * n_up / max(len(f), 1), 1)} số sản phẩm"),
        dict(label="▼ Giảm giá", value=ui.num(n_down), sub=f"{ui.pct(100 * n_down / max(len(f), 1), 1)} số sản phẩm"),
        dict(label="Bắt đầu khuyến mãi", value=ui.num((f["promo_change_type"] == "bat_dau_khuyen_mai").sum()),
             sub="so với lần thu thập trước"),
        dict(label="Hết khuyến mãi", value=ui.num((f["promo_change_type"] == "het_khuyen_mai").sum()),
             sub="so với lần thu thập trước"),
    ])

    if moved.empty:
        st.info(f"{site} không đổi giá sản phẩm nào ngày {d:%d/%m/%Y}.", icon=":material/info:")
    else:
        left, right = st.columns([3, 2], gap="medium")
        with ui.card(parent=left, height="stretch"):
            g = (moved.assign(up=moved["price_change_type"].eq("tang_gia").astype(int),
                              down=-moved["price_change_type"].eq("giam_gia").astype(int))
                 .groupby("category_name")[["down", "up"]].sum())
            busiest = (g["up"] - g["down"]).idxmax()
            ui.card_title(f"{busiest} đổi giá nhiều nhất ({int(g.loc[busiest, 'up'] - g.loc[busiest, 'down'])} sản phẩm)",
                          "Số sản phẩm đổi giá theo nhóm hàng · ◀ giảm giá | tăng giá ▶", click="Bấm để lọc")
            g = g.loc[(g["up"] - g["down"]).sort_values(ascending=False).index].reset_index()
            g.columns = ["category_name", "Giảm giá", "Tăng giá"]
            st_g = ui.chart({
                "dataset": {"source": g},
                "legend": {"top": 0},
                "grid": {"left": 8, "right": 24, "top": 32, "bottom": 8, "containLabel": True},
                "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
                "xAxis": {"type": "value"},
                "yAxis": {"type": "category", "inverse": True, "axisTick": {"show": False}},
                "series": [
                    {"type": "bar", "name": "Giảm giá", "stack": "x", "encode": {"x": "Giảm giá", "y": "category_name"},
                     "itemStyle": {"color": ui.status_color("down")}, "selectedMode": "single", "cursor": "pointer",
                     "select": {"itemStyle": {"borderColor": ui.T("ink"), "borderWidth": 2}}},
                    {"type": "bar", "name": "Tăng giá", "stack": "x", "encode": {"x": "Tăng giá", "y": "category_name"},
                     "itemStyle": {"color": ui.status_color("up")}, "selectedMode": "single", "cursor": "pointer",
                     "select": {"itemStyle": {"borderColor": ui.T("ink"), "borderWidth": 2}}},
                ],
            }, height=60 + 30 * len(g), alt="Số sản phẩm tăng và giảm giá theo nhóm hàng",
                key=ui.dkey(f"bd_cat_{site}_{d}"), on_select="rerun")

        with ui.card(parent=right, height="stretch"):
            ui.card_title(f"Mức thay đổi trung vị: {ui.pct(moved['price_change_pct'].median(), 1, sign=True)}",
                          "Số sản phẩm theo khoảng % thay đổi giá", click="Bấm để lọc")
            bins = [-100, -30, -20, -10, -5, 0, 5, 10, 20, 30, 1000]
            labels = ["≤ -30%", "-30…-20%", "-20…-10%", "-10…-5%", "-5…0%", "0…5%", "5…10%", "10…20%", "20…30%", "≥ 30%"]
            h = pd.cut(moved["price_change_pct"], bins=bins, labels=labels).value_counts().reindex(labels, fill_value=0)
            h = h.rename("n").reset_index().rename(columns={"price_change_pct": "range"})
            h["chieu"] = [-1] * 5 + [1] * 5          # 5 khoảng đầu là giảm giá, 5 khoảng sau là tăng giá
            st_h = ui.chart({
                "dataset": {"source": h},
                "grid": {"left": 8, "right": 8, "top": 16, "bottom": 8, "containLabel": True},
                "tooltip": {"trigger": "axis", "valueFormatter": "%d sản phẩm"},
                "xAxis": {"type": "category", "axisLabel": {"rotate": 40, "interval": 0}},
                "yAxis": {"type": "value", "minInterval": 1},
                "visualMap": {"show": False, "dimension": 2, "pieces": [
                    {"lt": 0, "color": ui.status_color("down")}, {"gte": 0, "color": ui.status_color("up")}]},
                "series": [{"type": "bar", "encode": {"x": "range", "y": "n"}, "name": "Sản phẩm",
                            "itemStyle": {"borderRadius": [3, 3, 0, 0]}, "selectedMode": "single", "cursor": "pointer",
                            "select": {"itemStyle": {"borderColor": ui.T("ink"), "borderWidth": 2}}}],
            }, height=60 + 30 * len(g), alt="Phân bố mức thay đổi giá", key=ui.dkey(f"bd_hist_{site}_{d}"),
                on_select="rerun")

        # drill-down: thanh nhóm hàng (giảm / tăng) hoặc khoảng % vừa bấm -> lọc bảng sản phẩm bên dưới
        sel = (st_g or {}).get("selection", {}).get("selected") or []
        if sel and sel[0].get("data_indices"):
            c_name = g["category_name"].iloc[int(sel[0]["data_indices"][0])]
            way = "giam_gia" if sel[0].get("series_name") == "Giảm giá" else "tang_gia"
            moved = moved[(moved["category_name"] == c_name) & (moved["price_change_type"] == way)]
            picks.append(f"{c_name.lower()} · {'giảm' if way == 'giam_gia' else 'tăng'} giá")
            chips.append((f"{c_name} · {'giảm' if way == 'giam_gia' else 'tăng'} giá", f"bd_cat_{site}_{d}"))
        j = ui.picked_index(st_h)
        if j is not None and j < len(bins) - 1:
            moved = moved[(moved["price_change_pct"] > bins[j]) & (moved["price_change_pct"] <= bins[j + 1])]
            picks.append(f"thay đổi {labels[j]}")
            chips.append((f"Thay đổi {labels[j]}", f"bd_hist_{site}_{d}"))

    with ui.card():
        if picks:
            ui.card_title(f"{ui.num(len(moved))} sản phẩm: {' · '.join(picks)}",
                          "Xếp theo độ lớn % thay đổi, cả tăng lẫn giảm")
            ui.drill_chips(chips)
        else:
            ui.card_title("100 sản phẩm thay đổi giá nhiều nhất", "Xếp theo độ lớn % thay đổi, cả tăng lẫn giảm")
        movers = moved.reindex(moved["price_change_pct"].abs().sort_values(ascending=False).index).head(100)
        view = movers[["product_name", "category_name", "prev_price_vnd", "price_vnd", "price_change_pct",
                       "promo_change_type", "product_url"]].copy()
        view["promo_change_type"] = view["promo_change_type"].map({
            "bat_dau_khuyen_mai": "Bắt đầu khuyến mãi", "het_khuyen_mai": "Hết khuyến mãi",
            "giam_sau_hon": "Giảm sâu hơn", "giam_it_hon": "Giảm ít hơn", "khong_doi": "–"})
        st.dataframe(ui.fmt_table(view, money=["prev_price_vnd", "price_vnd"], signed_percent=["price_change_pct"]),
                     hide_index=True, alt="Sản phẩm thay đổi giá nhiều nhất",
                     column_config={"product_name": st.column_config.TextColumn("Sản phẩm", width="large"),
                                    "category_name": "Nhóm", "prev_price_vnd": "Giá trước", "price_vnd": "Giá mới",
                                    "price_change_pct": "Thay đổi", "promo_change_type": "Khuyến mãi",
                                    "product_url": st.column_config.LinkColumn("Link", display_text="Mở")})
        full = moved_all.assign(site_name=site, snapshot_date=d).sort_values("price_change_pct")
        full["promo_change_type"] = full["promo_change_type"].map({
            "bat_dau_khuyen_mai": "Bắt đầu khuyến mãi", "het_khuyen_mai": "Hết khuyến mãi",
            "giam_sau_hon": "Giảm sâu hơn", "giam_it_hon": "Giảm ít hơn", "khong_doi": "–"})
        ui.excel_button(full, f"Biến động giá {site} {d:%d-%m-%Y}", {
            "snapshot_date": "Ngày", "site_name": "Siêu thị", "product_name": "Sản phẩm", "category_name": "Nhóm hàng",
            "prev_price_vnd": "Giá trước (đ)", "price_vnd": "Giá mới (đ)", "price_change_pct": "Thay đổi (%)",
            "promo_change_type": "Khuyến mãi", "product_url": "Link"},
            note=f"Toàn bộ {len(full)} sản phẩm đổi giá (bảng trên màn hình chỉ hiện 100 thay đổi lớn nhất)")

    with ui.card():
        ui.card_title("Lịch sử giá một sản phẩm", "Gõ một phần tên rồi chọn sản phẩm")
        kw = st.text_input("Tìm sản phẩm", placeholder="ví dụ: sữa tươi, kiwi, nước mắm", key="kw",
                           icon=":material/search:")
        if kw:
            found = q("""select product_key, product_name || ' (' || site || ')' as label from marts.dim_product
                         where product_name ilike ? order by product_name limit 200""", f"%{kw}%")
            if found.empty:
                st.info("Không tìm thấy sản phẩm.", icon=":material/search_off:")
            else:
                labels = dict(zip(found["product_key"], found["label"]))
                key = st.selectbox("Sản phẩm", list(labels), format_func=labels.get, key="hist_product")
                hist = q("""select strftime(snapshot_date, '%d/%m') as ngay, price_vnd as "Giá bán",
                                   list_price_vnd as "Giá gốc"
                            from marts.fct_price_daily where product_key = ? order by snapshot_date""", key)
                ui.chart({
                    "dataset": {"source": hist},
                    "legend": {"top": 0},
                    "grid": {"left": 8, "right": 16, "top": 36, "bottom": 8, "containLabel": True},
                    "tooltip": {"trigger": "axis", "valueFormatter": "localized"},
                    "xAxis": {"type": "category", "boundaryGap": False},
                    "yAxis": {"type": "value", "scale": True, "axisLabel": {"formatter": "compact"}},
                    "series": [
                        {"type": "line", "name": "Giá bán", "symbolSize": 9, "smooth": True,
                         "areaStyle": {"opacity": 0.15}, "lineStyle": {"width": 3}},
                        {"type": "line", "name": "Giá gốc", "symbolSize": 7, "lineStyle": {"type": "dashed"}},
                    ],
                }, height=320, alt=f"Lịch sử giá của {labels[key]}")

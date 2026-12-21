"""So sánh siêu thị theo nhóm hàng: đơn giá trung vị (đ/kg, đ/lít), khuyến mãi, chủng loại; chỉ số giá."""

import pandas as pd
import streamlit as st
import ui
from data import LATEST, q, selected_sites, selected_snapshot, snapshot_filter


def render():
    METRICS = {
        "Đơn giá đ/kg": ("median_price_per_kg", "money"),
        "Đơn giá đ/lít": ("median_price_per_litre", "money"),
        "% đang giảm giá": ("discounted_share_pct", "pct"),
        "Mức giảm trung bình": ("avg_discount_pct", "pct"),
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
    if d != LATEST and missing:
        st.caption(f":material/info: Ngày {d:%d/%m} chưa có dữ liệu của **{', '.join(missing)}** "
                   f"(chưa tới lượt thu thập hoặc máy tắt hôm đó) – chọn “{LATEST}” để so sánh đủ.")
    sites = selected_sites(present)
    only_all = st.toggle("Chỉ nhóm có ở mọi siêu thị đã chọn", value=False, key="only_all")

    df = df_all[df_all["site_name"].isin(sites) & df_all[col].notna()]
    n_sites = df.groupby("category_name")["site_name"].transform("nunique")
    df = df[n_sites == len(sites)] if only_all else df[n_sites >= min(2, len(sites))]
    if df.empty:
        st.info("Không có nhóm hàng nào có chỉ số này.", icon=":material/info:")
        return

    wide = (df.pivot_table(index=["sort_order", "category_name"], columns="site_name", values=col)
            .reset_index().drop(columns="sort_order"))
    cols = [s for s in ui.SITES if s in wide.columns]
    # biểu đồ: % đổi về tỉ lệ (0–1) để dùng định dạng "percent" kiểu Việt Nam (22,6%); bảng vẫn dùng `wide`
    cw = wide.copy()
    if kind == "pct":
        cw[cols] = (cw[cols] / 100).round(3)
    fmt = {"money": "localized", "pct": "percent", "int": "localized"}[kind]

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
        ui.kpi_tiles([
            dict(label="Đơn giá trung vị thấp nhất ở nhiều nhóm nhất", value=top_cheap.index[0],
                 sub=f"{top_cheap.iloc[0]}/{len(cheapest)} nhóm hàng"),
            dict(label="Đơn giá trung vị cao nhất ở nhiều nhóm nhất", value=top_dear.index[0],
                 sub=f"{top_dear.iloc[0]}/{len(dearest)} nhóm hàng"),
            dict(label="Chênh lệch cao nhất / thấp nhất", value=ui.pct(spread.median(), 0, sign=True),
                 sub="trung vị các nhóm hàng"),
        ])
        st.caption("Đơn giá trung vị cả nhóm phản ánh cơ cấu mặt hàng mỗi nơi bán; muốn so đúng một món, xem trang "
                   "**So giá cùng mặt hàng**.")

    left, right = st.columns([3, 2], gap="medium") if show_index else (st.container(), None)
    with ui.card(parent=left, height="stretch"):
        unit_note = {"median_price_per_kg": " · chỉ tính nhóm hàng mà đa số sản phẩm bán theo kg",
                     "median_price_per_litre": " · chỉ tính nhóm hàng mà đa số sản phẩm bán theo lít"}.get(col, "")
        ui.card_title(label + " theo nhóm hàng", "Rê chuột để xem giá trị" + unit_note, click="Bấm để xem sản phẩm")
        hb = ui.hbar_sites(cw, "category_name", cols, formatter=fmt,
                           axis_formatter={"money": "compact", "pct": "percent"}.get(kind))
        for se in hb["series"]:
            se.update({"selectedMode": "single", "cursor": "pointer",
                       "select": {"itemStyle": {"borderColor": ui.T("ink"), "borderWidth": 2}}})
        st_bar = ui.chart(hb, height=60 + (14 * len(cols) + 14) * len(wide), key=ui.dkey(f"ss_bar_{col}"),
                          on_select="rerun", alt=f"{label} theo nhóm hàng của từng siêu thị")
    pick = None                                    # (nhóm hàng, siêu thị) vừa bấm ở biểu đồ cột hoặc bảng nhiệt
    sel = (st_bar or {}).get("selection", {}).get("selected") or []
    if sel and sel[0].get("data_indices"):
        pick = (wide["category_name"].iloc[int(sel[0]["data_indices"][0])], sel[0].get("series_name"))

    if show_index:
        with ui.card(parent=right, height="stretch"):
            ui.card_title("Chỉ số đơn giá theo nhóm hàng",
                          "100 = trung vị các siêu thị trong nhóm · dưới 100 = thấp hơn, trên 100 = cao hơn",
                          click="Bấm để xem sản phẩm")
            long = index.reset_index().melt(id_vars="category_name", var_name="site_name", value_name="idx").dropna()
            cats = wide["category_name"].tolist()
            # Ô màu đậm (xa mức 100) dùng chữ trắng, ô nhạt dùng chữ tối để luôn đọc được
            cells = [{"name": f"{r.category_name} · {r.site_name}",
                      "value": [cols.index(r.site_name), cats.index(r.category_name), round(r.idx)],
                      "label": {"color": ui.T("on_high") if abs(r.idx - 100) >= 30 else ui.T("text")}}
                     for r in long.itertuples()]
            # Tên dài xuống 2 dòng để không đè lên cột bên cạnh
            short = {"Bách Hóa Xanh": "Bách Hóa\nXanh", "Co.op Online": "Co.op\nOnline", "Lotte Mart": "Lotte\nMart",
                     "Kingfoodmart": "Kingfood-\nmart", "Siêu thị GO!": "Siêu thị\nGO!"}
            st_hm = ui.chart({
                "tooltip": {"formatter": "{b}<br/>Chỉ số giá: {@[2]}"},
                "grid": {"left": 8, "right": 8, "top": 8, "bottom": 56, "containLabel": True},
                "xAxis": {"type": "category", "data": [short.get(s, s) for s in cols], "position": "top",
                          "axisLabel": {"interval": 0, "fontSize": 11, "lineHeight": 14}},
                "yAxis": {"type": "category", "data": cats, "inverse": True},
                "visualMap": {"min": 50, "max": 150, "calculable": True, "orient": "horizontal", "left": "center",
                              "bottom": 0, "itemHeight": 200, "dimension": 2, "text": ["cao hơn", "thấp hơn"],
                              "inRange": {"color": ui.diverging_colors()}},
                "series": [{"type": "heatmap", "data": cells, "cursor": "pointer", "selectedMode": "single",
                            "select": {"itemStyle": {"borderColor": ui.T("ink"), "borderWidth": 3}},
                            "label": {"show": True, "formatter": "{@[2]}", "fontWeight": 600},
                            "itemStyle": {"borderWidth": 2, "borderColor": ui.T("card"), "borderRadius": 4}}],
            }, height=60 + (14 * len(cols) + 14) * len(wide), alt="Chỉ số giá từng siêu thị theo nhóm hàng",
                key=ui.dkey(f"ss_hm_{col}"), on_select="rerun")
            i = ui.picked_index(st_hm)
            if i is not None and i < len(long):
                pick = (long["category_name"].iloc[i], long["site_name"].iloc[i])

    if pick:                                       # drill-down: sản phẩm của ô / thanh vừa bấm, rẻ nhất theo đơn giá
        p_cat, p_site = pick
        prods = q(f"""select p.product_name, s.site_name, t.price_vnd, t.list_price_vnd, t.discount_pct,
                             t.std_unit_price_vnd, t.std_unit, i.image_url, p.product_url
                      from marts.fct_price_daily t join marts.dim_product p using (product_key)
                      join marts.dim_site s on s.site = t.site
                      join marts.dim_category c on c.category_group = t.category_group
                      left join marts.dim_product_image i using (product_key)
                      where c.category_name = ? and s.site_name = ? and {cond}
                      order by t.std_unit_price_vnd nulls last, t.price_vnd""", p_cat, p_site, *params)
        with ui.card(stripe=ui.site_color(p_site)):
            ui.card_title(f"{p_cat} tại {p_site}: {ui.num(len(prods))} sản phẩm",
                          "Xếp theo đơn giá chuẩn tăng dần (rẻ nhất trước)")
            ui.drill_chips([(f"{p_cat} tại {p_site}", [f"ss_bar_{col}", f"ss_hm_{col}"])])
            prods["meta"] = prods.apply(lambda r: f"{ui.vnd(r.std_unit_price_vnd)}/{r.std_unit}"
                                        if pd.notna(r.std_unit_price_vnd) else "", axis=1)
            ui.product_cards(prods, limit=12, show_site=False)

    with st.expander("Bảng số liệu", icon=":material/table:"):
        show = wide.rename(columns={"category_name": "Nhóm hàng"})
        st.dataframe(ui.fmt_table(show, money=cols if kind == "money" else (),
                                  percent=cols if kind == "pct" else (), ints=cols if kind == "int" else ()),
                     hide_index=True, alt=f"Bảng {label} theo nhóm hàng")
        ui.excel_button(show, f"So sánh {label}", key="xlsx_so_sanh_nhom")

    # ---------------------------------------------------------------- tìm một sản phẩm ở mọi siêu thị
    with ui.card():
        ui.card_title("Tra cứu đơn giá theo tên sản phẩm",
                      "Gõ một phần tên – so đơn giá chuẩn (đ/kg, đ/lít, đ/đơn vị) giữa các siêu thị, lần thu thập mới nhất")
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

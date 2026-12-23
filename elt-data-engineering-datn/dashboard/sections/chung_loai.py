"""Biến động chủng loại hàng (mart_assortment_change): sản phẩm mới lên kệ / ngừng bán trong khoảng tính đến ngày chọn ở lịch.

Ngừng bán = vắng ít nhất k lần thu thập đủ liên tiếp (tính vào ngày đầu tiên vắng; k theo web, var assort_min_absent).
Bách Hóa Xanh không có ngừng bán (web ẩn hàng hết) -> thay đổi ròng không tính BHX. Không gồm Kingfoodmart; GO! từ 12/12.
"""

import datetime as dt

import pandas as pd
import streamlit as st

import ui
from data import q, selected_sites
from sections.hh_common import ddmm, mark_day, ref_date

_EVENTS = """
select e.change_date, e.change_type, d.site_name, e.price_vnd,
       coalesce(c.category_name, e.menu_group)                                     as group_name,
       coalesce(p.product_name, m.product_name)                                    as product_name,
       coalesce(p.product_url, m.product_url)                                      as product_url
from marts.mart_assortment_change e
join marts.dim_site d on d.site = e.site
left join marts.dim_category c on c.category_group = e.category_group
left join marts.dim_product p on p.product_key = e.product_key
left join marts.mart_fnb_menu m on m.product_key = e.product_key and m.snapshot_date = e.observed_date
"""
_TYPE = {"moi": "Mới lên kệ", "ngung": "Ngừng bán"}
_WIN = {"Ngày đã chọn": 1, "7 ngày đến ngày chọn": 7, "30 ngày đến ngày chọn": 30}


def render():
    d = ref_date("fct_price_daily")
    if d is None:
        return
    ev = q(_EVENTS)
    if ev.empty:
        st.info("Chưa đủ dữ liệu để tính biến động chủng loại.", icon=":material/info:")
        return
    ev["change_date"] = pd.to_datetime(ev["change_date"]).dt.date
    ev["loai"] = ev["change_type"].map(_TYPE)
    ev["group_name"] = ui.menu_group(ev["group_name"].fillna(""))
    sites = [s for s in ui.SITES if s in selected_sites(ev["site_name"].unique().tolist())]
    ev = ev[ev["site_name"].isin(sites)]

    win = st.segmented_control("Khoảng thời gian", list(_WIN), default="7 ngày đến ngày chọn", required=True,
                               key="cl_win")
    start = d - dt.timedelta(days=_WIN[win] - 1)
    cur = ev[(ev["change_date"] >= start) & (ev["change_date"] <= d)]
    period = f"ngày {d:%d/%m}" if _WIN[win] == 1 else f"{start:%d/%m}–{d:%d/%m}"
    n_moi, n_ngung = int((cur["change_type"] == "moi").sum()), int((cur["change_type"] == "ngung").sum())
    net = int(((cur["change_type"] == "moi") & (cur["site_name"] != "Bách Hóa Xanh")).sum()) - n_ngung
    cnt = (cur.pivot_table(index="site_name", columns="change_type", values="product_name", aggfunc="count",
                           fill_value=0).reindex(sites, fill_value=0))
    for k in _TYPE:
        if k not in cnt:
            cnt[k] = 0
    busiest = cnt.sum(axis=1).idxmax() if len(cur) else "–"
    ui.kpi_tiles([
        dict(label="Sản phẩm mới lên kệ", value=ui.num(n_moi), sub=period),
        dict(label="Sản phẩm ngừng bán", value=ui.num(n_ngung), sub="vắng ≥ k lần thu thập đủ liên tiếp"),
        dict(label="Thay đổi ròng", value=f"{net:+,}".replace(",", "."),
             sub="mới trừ ngừng bán" + (" · không tính BHX" if "Bách Hóa Xanh" in sites else "")),
        dict(label="Đổi mới nhiều nhất", value=busiest,
             sub=f"{ui.num(cnt.sum(axis=1).max())} sản phẩm mới + ngừng bán" if len(cur) else period),
    ])
    st.caption("Chỉ tính ngày thu thập đủ (≥ 90% trung vị). Ngừng bán = vắng ≥ k ngày, k chọn để tỉ lệ quay lại "
               "< 10%: k = 3, Co.op k = 5, GO! k = 7. Bách Hóa Xanh ẩn hàng hết nên không tính ngừng bán. Không gồm Kingfoodmart.")

    left, right = st.columns([2, 3], gap="medium")
    with ui.card(parent=left, height="stretch"):
        w = cnt.rename(columns=_TYPE).reset_index()
        ui.card_title(f"{busiest} thay đổi danh mục hàng nhiều nhất" if len(cur) else "Không có thay đổi",
                      f"Số sản phẩm mới lên kệ và ngừng bán, {period}")
        ui.chart({
            "dataset": {"source": w},
            "legend": {"top": 0},
            "grid": {"left": 8, "right": 32, "top": 32, "bottom": 8, "containLabel": True},
            "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
            "xAxis": {"type": "value", "minInterval": 1},
            "yAxis": {"type": "category", "inverse": True, "axisTick": {"show": False}},
            "series": [{"type": "bar", "name": n, "encode": {"x": n, "y": "site_name"},
                        "itemStyle": {"color": col, "borderRadius": [0, 3, 3, 0]},
                        "label": {"show": True, "position": "right"}}
                       for n, col in [("Mới lên kệ", ui.T("ink")), ("Ngừng bán", ui.T("faint"))]],
        }, height=340, alt="Số sản phẩm mới và ngừng bán theo website")

    with ui.card(parent=right, height="stretch"):
        ui.card_title("Sản phẩm mới và ngừng bán theo ngày", "Trên: mới · dưới: ngừng bán")
        site = st.segmented_control("Website", sites, default=sites[0], required=True, key="cl_site")
        one = ev[ev["site_name"] == site]
        by = (one.pivot_table(index="change_date", columns="change_type", values="product_name", aggfunc="count",
                              fill_value=0).reindex(columns=list(_TYPE), fill_value=0).reset_index()
              .sort_values("change_date"))
        by = by.assign(ngay=ddmm(by["change_date"]), ngung=-by["ngung"])
        c = ui.site_color(site)
        ui.chart({
            "dataset": {"source": by[["ngay", "moi", "ngung"]]},
            "legend": {"top": 0},
            "grid": {"left": 8, "right": 16, "top": 36, "bottom": 8, "containLabel": True},
            "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
            "xAxis": {"type": "category", "axisTick": {"show": False}},
            "yAxis": {"type": "value", "minInterval": 1},
            "series": [
                {"type": "bar", "name": "Mới lên kệ", "stack": "x", "encode": {"x": "ngay", "y": "moi"},
                 "itemStyle": {"color": c, "borderRadius": [3, 3, 0, 0]}, "markLine": mark_day(f"{d:%d/%m}")},
                {"type": "bar", "name": "Ngừng bán", "stack": "x", "encode": {"x": "ngay", "y": "ngung"},
                 "itemStyle": {"color": ui.tint(c, 0.4), "borderRadius": [0, 0, 3, 3]}},
            ],
        }, height=280, alt=f"Sản phẩm mới và ngừng bán theo ngày của {site}")

    if cur.empty:
        st.info(f"Không có sản phẩm mới hay ngừng bán trong {period}.", icon=":material/info:")
        return
    with ui.card():
        g = (cur.pivot_table(index="group_name", columns="loai", values="product_name", aggfunc="count", fill_value=0)
             .reindex(columns=list(_TYPE.values()), fill_value=0)
             .assign(tong=lambda x: x.sum(axis=1)).sort_values("tong", ascending=False).head(15).reset_index())
        ui.card_title(f"{g['group_name'].iloc[0]} là nhóm hàng thay đổi nhiều nhất",
                      f"Số sản phẩm theo nhóm · top 15 · {period}",
                      click="Bấm để lọc")
        gs = ui.chart({
            "dataset": {"source": g},
            "legend": {"top": 0},
            "grid": {"left": 8, "right": 24, "top": 32, "bottom": 8, "containLabel": True},
            "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
            "xAxis": {"type": "value", "minInterval": 1},
            "yAxis": {"type": "category", "inverse": True, "axisTick": {"show": False}},
            "series": [{"type": "bar", "name": n, "stack": "x", "encode": {"x": n, "y": "group_name"},
                        "itemStyle": {"color": col}, "selectedMode": "single", "cursor": "pointer",
                        "select": {"itemStyle": {"borderColor": ui.T("ink"), "borderWidth": 2}}}
                       for n, col in [("Mới lên kệ", ui.T("ink")), ("Ngừng bán", ui.T("faint"))]],
        }, height=120 + 26 * len(g), alt="Sản phẩm mới và ngừng bán theo nhóm hàng",
            key=ui.dkey(f"cl_grp_{d}_{_WIN[win]}"), on_select="rerun")

    lst = cur
    i = ui.picked_index(gs)
    pick = g["group_name"].iloc[i] if i is not None and i < len(g) else None
    if pick:
        lst = lst[lst["group_name"] == pick]
    with ui.card():
        kind = st.segmented_control("Loại", list(_TYPE.values()), default="Mới lên kệ", required=True, key="cl_kind")
        lst = lst[lst["loai"] == kind].sort_values("change_date", ascending=False)
        ui.card_title(f"{ui.num(len(lst))} sản phẩm {kind.lower()}, {period}" + (f" · {pick.lower()}" if pick else ""),
                      "Giá: lần ghi nhận đầu (mới) / cuối (ngừng bán)")
        if pick:
            ui.drill_chips([(pick, f"cl_grp_{d}_{_WIN[win]}")])
        cols = ["change_date", "product_name", "site_name", "group_name", "price_vnd", "product_url"]
        st.dataframe(ui.fmt_table(lst[cols], money=["price_vnd"]), hide_index=True, height=380,
                     alt=f"Danh sách sản phẩm {kind.lower()}",
                     column_config={
                         "change_date": st.column_config.DateColumn("Ngày", format="DD/MM"),
                         "product_name": st.column_config.TextColumn("Sản phẩm", width="large"),
                         "site_name": "Website", "group_name": "Nhóm", "price_vnd": "Giá",
                         "product_url": st.column_config.LinkColumn("Link", display_text="Mở")})
        ui.excel_button(cur[["change_date", "loai", *cols[1:]]], "Biến động chủng loại", {
            "change_date": "Ngày", "loai": "Loại", "product_name": "Sản phẩm", "site_name": "Website",
            "group_name": "Nhóm", "price_vnd": "Giá (đ)", "product_url": "Link"}, note=period)

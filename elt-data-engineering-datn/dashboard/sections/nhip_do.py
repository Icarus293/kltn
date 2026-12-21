"""Nhịp độ giá & khuyến mãi: ngày đổi giá hàng loạt, bắt đầu / hết khuyến mãi, giá ổn định hay hay đổi, độ dài đợt khuyến mãi."""

import pandas as pd
import streamlit as st
import ui
from data import q, selected_sites


def render():
    THU = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]

    dyn = q("""select d.*, s.site_name from marts.mart_price_dynamics d join marts.dim_site s using (site)
               where d.n_compared > 0 order by d.snapshot_date""")
    if dyn.empty:
        st.info("Cần ít nhất 2 ngày thu thập liên tiếp để tính nhịp độ đổi giá.", icon=":material/info:")
        return
    sites = [s for s in ui.SUPERMARKETS if s in selected_sites(dyn["site_name"].unique().tolist())]
    dyn = dyn[dyn["site_name"].isin(sites)].copy()
    dyn["snapshot_date"] = pd.to_datetime(dyn["snapshot_date"])
    dyn["ngay"] = dyn["snapshot_date"].map(lambda d: f"{d:%d/%m} {THU[d.weekday()]}")
    days = dyn.drop_duplicates("ngay").sort_values("snapshot_date")["ngay"].tolist()

    # ---------------------------------------------------------------- lịch đổi giá
    with ui.card():
        hm = dyn.assign(label=dyn["pct_price_changed"].map(lambda v: ui.pct(v, 1)))
        pk = hm.loc[hm["pct_price_changed"].idxmax()]
        ui.card_title(f"Đợt đổi giá lớn nhất: {pk.site_name} ngày {pk.ngay} ({ui.pct(pk.pct_price_changed, 1)} sản phẩm)",
                      "Tỉ lệ sản phẩm đổi giá so với ngày liền trước – ô đậm là ngày đổi giá hàng loạt "
                      "(thường trùng ngày đổi chương trình khuyến mãi)")
        ui.chart({
            "dataset": {"source": hm[["ngay", "site_name", "pct_price_changed", "label", "n_price_changed",
                                      "n_promo_start", "n_promo_end", "n_compared"]]},
            "tooltip": {"formatter": "{@site_name} · {@ngay}<br/>Đổi giá: {@label} ({@n_price_changed} / "
                                     "{@n_compared} sản phẩm)<br/>Bắt đầu khuyến mãi: {@n_promo_start} · "
                                     "Hết khuyến mãi: {@n_promo_end}"},
            "grid": {"left": 8, "right": 8, "top": 8, "bottom": 76, "containLabel": True},
            "xAxis": {"type": "category", "data": days, "axisLabel": {"interval": 0}, "splitArea": {"show": True}},
            "yAxis": {"type": "category", "data": sites, "inverse": True, "splitArea": {"show": True}},
            "visualMap": {"min": 0, "max": float(max(hm["pct_price_changed"].max(), 1)), "calculable": True,
                          "orient": "horizontal", "left": "center", "bottom": 0, "itemHeight": 260,
                          "inRange": {"color": ui.sequential_colors()}, "dimension": 2, "text": ["nhiều", "ít"]},
            "series": [{"type": "heatmap", "encode": {"x": "ngay", "y": "site_name"},
                        "label": {"show": True, "formatter": "{@label}", "fontSize": 11},
                        "itemStyle": {"borderWidth": 2, "borderColor": ui.T("card"), "borderRadius": 4}}],
        }, height=160 + 44 * len(sites), alt="Tỉ lệ sản phẩm đổi giá theo ngày và siêu thị")

    left, right = st.columns([3, 2], gap="medium")

    # ---------------------------------------------------------------- bắt đầu / hết khuyến mãi theo ngày
    with ui.card(parent=left, height="stretch"):
        ui.card_title("Sản phẩm bắt đầu và hết khuyến mãi theo ngày",
                      "Phía trên: bắt đầu giảm giá · phía dưới: hết giảm giá")
        site = st.segmented_control("Siêu thị", sites, default=sites[0], required=True, key="nd_site")
        one = dyn[dyn["site_name"] == site].assign(het=lambda x: -x["n_promo_end"])
        ui.chart({
            "dataset": {"source": one[["ngay", "n_promo_start", "het"]]},
            "legend": {"top": 0},
            "grid": {"left": 8, "right": 16, "top": 36, "bottom": 8, "containLabel": True},
            "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
            "xAxis": {"type": "category", "axisTick": {"show": False}},
            "yAxis": {"type": "value", "minInterval": 1},
            "series": [
                {"type": "bar", "name": "Bắt đầu khuyến mãi", "stack": "x", "encode": {"x": "ngay", "y": "n_promo_start"},
                 "itemStyle": {"color": ui.site_color(site), "borderRadius": [3, 3, 0, 0]}},
                {"type": "bar", "name": "Hết khuyến mãi", "stack": "x", "encode": {"x": "ngay", "y": "het"},
                 "itemStyle": {"color": ui.tint(ui.site_color(site), 0.4), "borderRadius": [0, 0, 3, 3]}},
            ],
        }, height=320, alt=f"Số sản phẩm bắt đầu và hết khuyến mãi theo ngày của {site}")

    # ---------------------------------------------------------------- giá "đứng" hay "động"
    with ui.card(parent=right, height="stretch"):
        n_all = int(q("select count(distinct snapshot_date) as n from marts.fct_price_daily")["n"].iloc[0])
        n = st.slider("Số ngày gần nhất", 3, max(3, min(n_all, 30)), min(7, max(3, n_all)), key="nd_days")
        ui.card_title(f"Tỉ lệ sản phẩm đổi giá ít nhất một lần trong {n} ngày",
                      f"Chỉ tính sản phẩm có mặt đủ {n} ngày gần nhất (số trong ngoặc) – càng cao, giá càng hay đổi")
        st_ = q("""
            with last as (select distinct snapshot_date as d from marts.fct_price_daily order by d desc limit ?),
            p as (
                select f.site, f.product_key, count(*) as n,
                       bool_or(f.price_change_type in ('tang_gia', 'giam_gia')
                               and f.snapshot_date > (select min(d) from last)) as changed
                from marts.fct_price_daily f where f.snapshot_date in (select d from last) group by 1, 2)
            select s.site_name, count(*) filter (where p.n = ?) as panel,
                   round(100.0 * count(*) filter (where p.n = ? and p.changed)
                         / nullif(count(*) filter (where p.n = ?), 0), 1) as pct
            from p join marts.dim_site s using (site) group by 1""", n, n, n, n)
        st_ = st_[st_["site_name"].isin(sites) & (st_["panel"] > 0)]
        st_ = st_.set_index("site_name").reindex([s for s in sites if s in set(st_["site_name"])]).reset_index()
        st_["label"] = st_.apply(lambda r: f"{ui.pct(r['pct'], 1)} ({ui.num(r['panel'])})", axis=1)
        ui.chart({
            "dataset": {"source": st_},
            "grid": {"left": 8, "right": 96, "top": 8, "bottom": 8, "containLabel": True},
            "tooltip": {"formatter": "{@site_name}: {@label} sản phẩm"},
            "xAxis": {"type": "value", "axisLabel": {"formatter": "{value}%"}},
            "yAxis": {"type": "category", "inverse": True, "axisTick": {"show": False}},
            "series": [{"type": "bar", "encode": {"x": "pct", "y": "site_name"}, "barCategoryGap": "35%",
                        "label": {"show": True, "position": "right", "formatter": "{@label}"},
                        "itemStyle": {"borderRadius": [0, 4, 4, 0]},
                        "colorBy": "data"}],
            "color": [ui.site_color(s) for s in st_["site_name"]],
        }, height=320, alt="Tỉ lệ sản phẩm đổi giá ít nhất một lần theo siêu thị")

    # ---------------------------------------------------------------- độ dài đợt khuyến mãi
    with ui.card():
        ui.card_title("Độ dài một đợt khuyến mãi", "Đợt = các lần thu thập liên tiếp còn giảm giá. Chỉ đợt thấy được cả "
                      "ngày bắt đầu lẫn ngày kết thúc mới đo được số ngày")
        ep = q("""select site_name, count(*) as dot,
                         count(*) filter (where started_before_tracking) as cat_dau,
                         count(*) filter (where is_ongoing) as dang_giam,
                         count(*) filter (where is_complete) as du_hai_dau,
                         median(duration_days) filter (where is_complete) as trung_vi,
                         max(duration_days) filter (where is_complete) as dai_nhat
                  from marts.mart_promo_episode group by 1""")
        ep = ep[ep["site_name"].isin(sites)].set_index("site_name").reindex(
            [s for s in sites if s in set(ep["site_name"])]).reset_index()
        st.dataframe(ep, hide_index=True, alt="Thống kê đợt khuyến mãi theo siêu thị", column_config={
            "site_name": "Siêu thị", "dot": "Số đợt", "cat_dau": "Đã có từ trước khi theo dõi",
            "dang_giam": "Đang diễn ra", "du_hai_dau": "Đủ hai đầu",
            "trung_vi": st.column_config.NumberColumn("Trung vị (ngày)", format="%.1f"),
            "dai_nhat": st.column_config.NumberColumn("Dài nhất (ngày)", format="%d")})
        first = pd.to_datetime(q("select min(snapshot_date) as d from marts.fct_price_daily")["d"].iloc[0])
        st.caption(f":material/info: Dữ liệu bắt đầu từ {first:%d/%m/%Y}: đợt đã có từ ngày đầu hoặc vẫn đang diễn ra "
                   "chưa biết độ dài thật, nên con số chỉ đáng tin khi cột *Đủ hai đầu* đủ lớn (cần vài tuần dữ liệu).")
        ui.excel_button(dyn, "Nhịp độ đổi giá theo ngày", {
            "snapshot_date": "Ngày", "site_name": "Siêu thị", "n_compared": "Sản phẩm so sánh được",
            "n_price_changed": "Đổi giá", "n_price_up": "Tăng giá", "n_price_down": "Giảm giá",
            "n_promo_start": "Bắt đầu khuyến mãi", "n_promo_end": "Hết khuyến mãi", "pct_price_changed": "% đổi giá",
            "pct_discounted": "% đang giảm giá"})

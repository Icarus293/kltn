"""Tình trạng hết hàng (mart_stock_status) tại ngày chọn ở lịch.

Web hiện CẢ danh mục của chuỗi nhưng tình trạng hàng của MỘT cửa hàng / kho cố định -> nhiều sản phẩm mang nhãn hết
hàng suốt kỳ vì cửa hàng không kinh doanh. Vì vậy tách (cột oos_type ở dbt):
  - Hết hàng tạm thời (tam_thoi) = đứt hàng – chỉ số chính "tỉ lệ đứt hàng" = tạm thời / (còn hàng + tạm thời);
  - Hết hàng kéo dài (keo_dai)  = hết >= 7 lần thu thập liên tiếp hoặc hết từ ngày bắt đầu theo dõi.
Mỗi biểu đồ trả lời đúng một câu hỏi, tiêu đề là kết luận, phụ đề nói cách đọc.
"""

import pandas as pd
import streamlit as st

import ui
from data import q, selected_sites
from sections.hh_common import ddmm, mark_day, ref_date


def _intro():
    st.html("""<div class='hh-intro'>
      <div class='g'>
        <span><b>Hết hàng tạm thời</b>: hết &lt; 7 lần thu thập liên tiếp.</span>
        <span><b>Hết hàng kéo dài</b>: hết ≥ 7 lần liên tiếp hoặc từ ngày đầu theo dõi – ước lượng điểm bán không
        kinh doanh.</span>
        <span><b>Tỉ lệ đứt hàng</b> = tạm thời ÷ (còn hàng + tạm thời).</span>
      </div></div>
      <style>.hh-intro{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:10px 16px;
      font-size:13.5px;color:var(--muted);line-height:1.55}.hh-intro .q{color:var(--ink)}
      .hh-intro .g{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}
      .hh-intro .g span{border-left:3px solid var(--line2);padding-left:10px}.hh-intro b{color:var(--ink)}</style>""")


def render():
    d = ref_date("mart_stock_status", "Co.op Online, Kingfoodmart có nhãn hết hàng từ 05/12; Lotte Mart từ 16/12.")
    if d is None:
        return
    daily = q("""
        select s.snapshot_date, x.site_name, count(*) as n,
               count(*) filter (where oos_type = 'tam_thoi')        as n_tmp,
               count(*) filter (where oos_type = 'keo_dai')         as n_long,
               count(*) filter (where stock_change = 'vua_het')     as n_new_oos,
               count(*) filter (where stock_change = 'co_hang_lai') as n_back
        from marts.mart_stock_status s join marts.dim_site x using (site) group by 1, 2 order by 1""")
    sites = [s for s in ui.SITES if s in selected_sites(daily["site_name"].unique().tolist())]
    daily = daily[daily["site_name"].isin(sites)].copy()
    daily["rate"] = daily["n_tmp"] / (daily["n"] - daily["n_long"])          # tỉ lệ đứt hàng
    daily["ngay"] = ddmm(daily["snapshot_date"])
    daily["snapshot_date"] = pd.to_datetime(daily["snapshot_date"]).dt.date
    days = daily.drop_duplicates("ngay").sort_values("snapshot_date")["ngay"].tolist()
    now = daily[daily["snapshot_date"] == d].set_index("site_name")
    prev = (daily[daily["snapshot_date"] < d].sort_values("snapshot_date").groupby("site_name").tail(1)
            .set_index("site_name"))
    here = [s for s in sites if s in now.index]
    if not here:
        st.info(f"Ngày {d:%d/%m/%Y} không có website nào có nhãn hết hàng.", icon=":material/info:")
        return

    _intro()

    def delta(s):
        if s not in prev.index:
            return "kỳ đầu"
        return (f"{ui.change(100 * (now.loc[s, 'rate'] - prev.loc[s, 'rate']), 1, ' điểm %')} so với "
                f"{prev.loc[s, 'ngay']}")

    ui.kpi_tiles([
        dict(label=f"Tỉ lệ đứt hàng – {s}", value=ui.pct(100 * now.loc[s, "rate"], 1),
             sub=f"{ui.num(now.loc[s, 'n_tmp'])} sản phẩm · {delta(s)}",
             spark=daily[daily["site_name"] == s]["rate"].tolist(), color=ui.site_color(s))
        for s in here
    ] + [dict(label="Mới hết hàng / có hàng trở lại", value=f"{ui.num(now['n_new_oos'].sum())} / "
              f"{ui.num(now['n_back'].sum())}", sub="so với lần thu thập trước")])

    # ---------------------------------------------------------------- 1. vì sao nhãn "hết hàng" nhiều
    left, right = st.columns([2, 3], gap="medium")
    with ui.card(parent=left, height="stretch"):
        mix = pd.DataFrame({
            "site_name": here,
            "Còn hàng": [(now.loc[s, "n"] - now.loc[s, "n_tmp"] - now.loc[s, "n_long"]) / now.loc[s, "n"] for s in here],
            "Hết hàng tạm thời": [now.loc[s, "n_tmp"] / now.loc[s, "n"] for s in here],
            "Hết hàng kéo dài": [now.loc[s, "n_long"] / now.loc[s, "n"] for s in here]})
        lo, hi = mix["Hết hàng tạm thời"].min(), mix["Hết hàng tạm thời"].max()
        ui.card_title(f"Nhãn \"hết hàng\" chủ yếu là hết kéo dài; hết tạm thời chỉ {ui.pct(100 * lo, 0)}–"
                      f"{ui.pct(100 * hi, 0)}",
                      f"Cơ cấu tình trạng hàng, % sản phẩm · {d:%d/%m}")
        colors = {"Còn hàng": ui.T("line2"), "Hết hàng tạm thời": ui.T("up"), "Hết hàng kéo dài": ui.T("faint")}
        ui.chart({
            "legend": {"top": 0},
            "grid": {"left": 8, "right": 16, "top": 32, "bottom": 8, "containLabel": True},
            "tooltip": {"trigger": "item"},
            "xAxis": {"type": "value", "max": 1, "axisLabel": {"formatter": "percent"}},
            "yAxis": {"type": "category", "inverse": True, "axisTick": {"show": False}, "data": here},
            "series": [{"type": "bar", "name": k, "stack": "all", "barWidth": "55%", "itemStyle": {"color": col},
                        "data": [ui.vn_item(round(float(v), 4), ui.pct(100 * v, 0) if v >= 0.04 else " ",
                                            f"{s} – {k}: {ui.pct(100 * v, 1)} sản phẩm",
                                            label={"show": True, "color": ui.T("ink"), "fontSize": 11})
                                 for s, v in zip(here, mix[k])]}
                       for k, col in colors.items()],
        }, height=300, alt="Cơ cấu sản phẩm theo tình trạng hàng")

    with ui.card(parent=right, height="stretch"):
        top = now.loc[here, "rate"].idxmax()
        ui.card_title(f"{top} đứt hàng nhiều nhất ngày {d:%d/%m} ({ui.pct(100 * now.loc[top, 'rate'], 1)})",
                      "Tỉ lệ đứt hàng theo ngày · các ngày đầu bị ước lượng thấp (thiếu lịch sử)")
        series = [{"type": "line", "name": s, "symbolSize": 6, **ui.site_line(s),
                   "data": [[r.ngay, r.rate] for r in daily[daily["site_name"] == s].itertuples()]} for s in sites]
        series[0]["markLine"] = mark_day(f"{d:%d/%m}")
        ui.chart({
            "legend": {"top": 0},
            "grid": {"left": 8, "right": 24, "top": 36, "bottom": 8, "containLabel": True},
            "tooltip": {"trigger": "axis", "valueFormatter": "percent"},
            "xAxis": {"type": "category", "data": days},
            "yAxis": {"type": "value", "min": 0, "axisLabel": {"formatter": "percent"}},
            "series": series,
        }, height=300, alt="Tỉ lệ đứt hàng theo ngày")

    # ---------------------------------------------------------------- 2. biến động hằng ngày + nhóm hàng
    det = q("""
        select s.product_key, x.site_name, c.category_name, s.is_out_of_stock, s.oos_type, s.stock_change,
               s.oos_since, s.oos_streak, s.price_vnd, s.discount_pct, p.product_name, p.product_url
        from marts.mart_stock_status s join marts.dim_site x using (site)
        join marts.dim_category c using (category_group) join marts.dim_product p using (product_key)
        where s.snapshot_date = ?""", d)
    det = det[det["site_name"].isin(here)].copy()
    det["oos_streak"] = pd.to_numeric(det["oos_streak"], errors="coerce").astype("Int64")   # Decimal -> số nguyên

    left, right = st.columns([2, 3], gap="medium")
    with ui.card(parent=left, height="stretch"):
        site = st.segmented_control("Siêu thị", here, default=here[0], required=True, key="hh_site")
        one = daily[daily["site_name"] == site].iloc[1:]
        ui.card_title(f"{site}: trung bình {ui.num(one['n_new_oos'].mean())} sản phẩm mới hết hàng, "
                      f"{ui.num(one['n_back'].mean())} có hàng trở lại mỗi ngày",
                      "Số sản phẩm chuyển trạng thái so với lần thu thập trước")
        c = ui.site_color(site)
        ui.chart({
            "dataset": {"source": one[["ngay", "n_new_oos", "n_back"]]},
            "legend": {"top": 0},
            "grid": {"left": 8, "right": 16, "top": 36, "bottom": 8, "containLabel": True},
            "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
            "xAxis": {"type": "category", "axisTick": {"show": False}},
            "yAxis": {"type": "value", "minInterval": 1},
            "series": [
                {"type": "bar", "name": "Mới hết hàng", "encode": {"x": "ngay", "y": "n_new_oos"},
                 "itemStyle": {"color": c, "borderRadius": [3, 3, 0, 0]}, "markLine": mark_day(f"{d:%d/%m}")},
                {"type": "bar", "name": "Có hàng trở lại", "encode": {"x": "ngay", "y": "n_back"},
                 "itemStyle": {"color": ui.tint(c, 0.45), "borderRadius": [3, 3, 0, 0]}},
            ],
        }, height=300, alt=f"Số sản phẩm mới hết hàng và có hàng trở lại của {site}")

    with ui.card(parent=right, height="stretch"):
        k = det[det["oos_type"].fillna("") != "keo_dai"]                       # hàng cửa hàng có kinh doanh
        grp = (k.groupby(["category_name", "site_name"])
               .agg(rate=("oos_type", lambda x: (x == "tam_thoi").mean()), n=("product_key", "size"))
               .reset_index().query("n >= 20"))
        cats = grp.groupby("category_name")["rate"].max().sort_values(ascending=False).index.tolist()
        tg = grp.loc[grp["rate"].idxmax()]
        ui.card_title(f"Tỉ lệ đứt hàng cao nhất: {tg.category_name} tại {tg.site_name} ({ui.pct(100 * tg.rate, 1)})",
                      f"Tỉ lệ đứt hàng theo nhóm hàng × siêu thị · {d:%d/%m} · nhóm ≥ 20 sản phẩm", click="Bấm để lọc")
        cells = [[here.index(r.site_name), cats.index(r.category_name), round(float(r.rate), 4), ui.pct(100 * r.rate, 1),
                  f"{r.category_name} tại {r.site_name}: {ui.pct(100 * r.rate, 1)} đứt hàng "
                  f"(n = {ui.num(r.n)})"]
                 for r in grp.itertuples()]
        st_hm = ui.chart({
            "tooltip": {"formatter": "{@[4]}"},
            "grid": {"left": 8, "right": 8, "top": 28, "bottom": 8, "containLabel": True},
            "xAxis": {"type": "category", "data": here, "position": "top", "axisTick": {"show": False}},
            "yAxis": {"type": "category", "data": cats, "inverse": True, "axisTick": {"show": False}},
            "visualMap": {"show": False, "min": 0, "max": float(max(grp["rate"].max(), 0.01)), "dimension": 2,
                          "inRange": {"color": [ui.T("card"), ui.T("up")]}},
            "series": [{"type": "heatmap", "data": cells, "cursor": "pointer", "selectedMode": "single",
                        "select": {"itemStyle": {"borderColor": ui.T("ink"), "borderWidth": 3}},
                        "label": {"show": True, "formatter": "{@[3]}", "fontSize": 11},
                        "itemStyle": {"borderWidth": 2, "borderColor": ui.T("card"), "borderRadius": 4}}],
        }, height=60 + 24 * len(cats), alt="Tỉ lệ đứt hàng theo nhóm hàng và siêu thị",
            key=ui.dkey(f"hh_hm_{d}"), on_select="rerun")

    # ---------------------------------------------------------------- 3. danh sách
    pick, lst_all = None, det
    i = ui.picked_index(st_hm)
    if i is not None and i < len(cells):
        s_name, c_name = here[cells[i][0]], cats[cells[i][1]]
        lst_all = det[(det["category_name"] == c_name) & (det["site_name"] == s_name)]
        pick = f"{c_name} tại {s_name}"
    with ui.card():
        kinds = {"Mới hết hàng": lst_all["stock_change"] == "vua_het",
                 "Có hàng trở lại": lst_all["stock_change"] == "co_hang_lai",
                 "Hết hàng tạm thời": lst_all["oos_type"] == "tam_thoi",
                 "Hết hàng kéo dài": lst_all["oos_type"] == "keo_dai"}
        kind = st.segmented_control("Danh sách", list(kinds), default="Mới hết hàng", required=True, key="hh_kind")
        lst = lst_all[kinds[kind].fillna(False)].sort_values(["site_name", "category_name"])
        ui.card_title(f"{ui.num(len(lst))} sản phẩm {kind.lower()} · {d:%d/%m}" + (f" · {pick}" if pick else ""))
        if pick:
            ui.drill_chips([(pick, f"hh_hm_{d}")])
        cols = ["product_name", "site_name", "category_name", "price_vnd", "discount_pct", "oos_since", "oos_streak",
                "product_url"]
        st.dataframe(ui.fmt_table(lst[cols], money=["price_vnd"]), hide_index=True, height=360,
                     alt=f"Danh sách sản phẩm {kind.lower()}",
                     column_config={
                         "product_name": st.column_config.TextColumn("Sản phẩm", width="medium"),
                         "site_name": "Siêu thị", "category_name": "Nhóm", "price_vnd": "Giá bán",
                         "discount_pct": st.column_config.NumberColumn("Giảm", format="%.0f%%"),
                         "oos_since": st.column_config.DateColumn("Hết từ", format="DD/MM"),
                         "oos_streak": st.column_config.NumberColumn("Số lần hết", format="%d",
                                                                     help="Số lần thu thập liên tiếp đã hết"),
                         "product_url": st.column_config.LinkColumn("Link", display_text="Mở")})
        ui.excel_button(lst[cols], f"Sản phẩm {kind.lower()}", {
            "product_name": "Sản phẩm", "site_name": "Siêu thị", "category_name": "Nhóm hàng",
            "price_vnd": "Giá bán (đ)", "discount_pct": "Giảm (%)", "oos_since": "Hết từ ngày",
            "oos_streak": "Số lần hết liên tiếp", "product_url": "Link"}, note=f"Ngày {d:%d/%m/%Y}", key=f"x_hh_{kind}")
    return d, here

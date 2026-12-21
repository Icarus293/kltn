"""Tổng quan (trang đầu tiên): quy mô dữ liệu, 8 nguồn, chỉ số chính theo ngày, tỉ lệ khuyến mãi theo ngày,
ưu đãi nổi bật có ảnh, cơ cấu nhóm hàng và mức khuyến mãi theo nhóm hàng. Theo bộ lọc chung ở thanh bên."""

import pandas as pd
import streamlit as st

import ui
from auth import can_view
from data import LATEST, q, selected_sites, selected_snapshot, snapshot_dates, snapshot_filter

dates = snapshot_dates()
quality = q("select snapshot_date, sum(rows_loaded) as n from marts.mart_crawl_quality group by 1")
ui.page_header("Tổng quan thị trường", chips=[f"<b>{len(dates)}</b> ngày dữ liệu ({dates[-1]:%d/%m} – {dates[0]:%d/%m/%Y})"])

SNAP = selected_snapshot()
LCOND, LPAR = snapshot_filter(SNAP, "f")
CHOSEN = selected_sites(ui.SITES)

# ---------------------------------------------------------------- 8 nguồn dữ liệu
by_site = q(f"""
    select s.site_name, count(*) as n, avg(f.is_discounted::int) * 100 as disc, max(f.snapshot_date) as d
    from marts.fct_price_daily f join marts.dim_site s using (site) where {LCOND} group by 1""", *LPAR
            ).set_index("site_name")
menu = q("""select s.site_name, count(*) as n, sum(is_combo::int) as combo, max(m.snapshot_date) as d
            from marts.mart_fnb_menu m join marts.dim_site s using (site)
            where m.snapshot_date = (select max(snapshot_date) from marts.mart_fnb_menu x where x.site = m.site)
            group by 1""").set_index("site_name")
cq = q("""select site_name, failed_count + skipped_count as bad from marts.mart_crawl_quality t
          where snapshot_date = (select max(snapshot_date) from marts.mart_crawl_quality x where x.site = t.site)"""
       ).set_index("site_name")["bad"]
cells, targets = [], []
role = (st.session_state.get("auth") or {}).get("role", "admin")
for site in [s for s in CHOSEN if s in by_site.index or s in menu.index]:
    if site in ui.SUPERMARKETS:     # bấm thẻ -> trang Phân tích từng siêu thị của đúng siêu thị đó; F&B -> Menu F&B
        targets.append(("app_pages/thuong_hieu.py", {"site": ui.SITE_CODE[site]}, f"Phân tích {site}")
                       if can_view(role, "thuong_hieu") else (None, None, ""))
    else:
        targets.append(("app_pages/menu_fnb.py", None, f"Menu {site}") if can_view(role, "menu_fnb") else (None, None, ""))
    if site in by_site.index:
        r = by_site.loc[site]
        main, sub = f"{ui.num(r.n)} sản phẩm", f"{ui.pct(r.disc, 0)} đang giảm giá"
    else:
        r = menu.loc[site]
        main, sub = f"{ui.num(r.n)} món", f"{int(r.combo)} combo"
    ok = cq.get(site, 0) == 0
    go = "Xem phân tích →" if site in ui.SUPERMARKETS else "Xem thực đơn →"
    cells.append(f"""<div class='src'><div class='bar' style='background:{ui.site_color(site)}'></div>
      {ui.brand_lockup(site, 36, ui.SITE_TAGLINE[site], 13.5)}
      <div class='nb'><b>{main}</b><span>{sub}</span></div>
      <div class='st'><span class='ds-dot' style='background:{ui.STATUS['ok'] if ok else ui.STATUS['warn']}'></span>
      {'Đủ danh mục' if ok else 'Thiếu danh mục'} · {pd.Timestamp(r.d):%d/%m}<em>{go}</em></div></div>""")
st.html("""<style>
.src{position:relative;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 16px 12px;
  overflow:hidden;height:100%;min-height:208px;transition:border-color .2s,box-shadow .25s}
.src .bar{position:absolute;left:0;right:0;top:0;height:3px;transition:height .25s}
.src .nb{margin-top:12px}.src .nb b{display:block;font-size:20px;font-weight:700;color:var(--ink);font-variant-numeric:tabular-nums}
.src .nb span{font-size:12.5px;color:var(--muted)}
.src .st{display:flex;align-items:center;gap:6px;white-space:nowrap;font-size:11.5px;color:var(--subtle);margin-top:8px;padding-top:8px;border-top:1px solid var(--line2)}
.src .st{position:relative}.src .st em{position:absolute;right:0;font-style:normal;font-weight:600;color:var(--accent);opacity:0;transform:translateX(-6px);background:var(--card);padding-left:6px;
  transition:opacity .2s,transform .2s}
[class*='st-key-lc_tq_']:hover .src{border-color:var(--faint);box-shadow:0 14px 30px rgba(60,30,15,.14)}
[class*='st-key-lc_tq_']:hover .src .bar{height:5px}
[class*='st-key-lc_tq_']:hover .src .st em{opacity:1;transform:none}
</style>""")
for i in range(0, len(cells), 4):
    for col, cell, (page, qp, label), site in zip(st.columns(4, gap="small"), cells[i:i + 4], targets[i:i + 4],
                                                  [s for s in CHOSEN if s in by_site.index or s in menu.index][i:i + 4]):
        with col:
            ui.link_card(f"tq_{ui.SITE_CODE[site]}", cell, page, qp, label)

# ---------------------------------------------------------------- chỉ số chính
daily = q("""
    select snapshot_date, count(*) as n, avg(is_discounted::int) * 100 as disc,
           count(*) filter (where price_change_type = 'tang_gia') as up,
           count(*) filter (where price_change_type = 'giam_gia') as down
    from marts.fct_price_daily group by 1 order by 1""")
t, p = daily.iloc[-1], (daily.iloc[-2] if len(daily) > 1 else None)
vs = f" so với {pd.Timestamp(p.snapshot_date):%d/%m}" if p is not None else ""
ui.section("Chỉ số chính", f"ngày {pd.Timestamp(t.snapshot_date):%d/%m/%Y}", 1)
ui.kpi_tiles([
    dict(label="Sản phẩm siêu thị", value=ui.num(t.n), spark=daily["n"].tolist(),
         sub=(ui.change(t.n - p.n, good_when_down=False).replace("ds-up", "x").replace("ds-down", "x") + vs)
         if p is not None else ""),
    dict(label="Tỉ lệ đang giảm giá", value=ui.pct(t.disc), spark=daily["disc"].tolist(),
         sub=(ui.change(t.disc - p.disc, 1, " điểm %", good_when_down=False) + vs) if p is not None else ""),
    dict(label="Sản phẩm tăng giá", value=ui.num(t.up), spark=daily["up"].tolist(), color=ui.PRICE["up"],
         sub="so với lần thu thập trước của chính sản phẩm"),
    dict(label="Sản phẩm giảm giá", value=ui.num(t.down), spark=daily["down"].tolist(), color=ui.PRICE["down"],
         sub="so với lần thu thập trước của chính sản phẩm"),
])

# ---------------------------------------------------------------- khuyến mãi theo ngày + bậc giảm
dyn = q("""select d.snapshot_date, s.site_name, d.pct_discounted from marts.mart_price_dynamics d
           join marts.dim_site s using (site) order by 1""")
dyn = dyn[dyn["site_name"].isin(CHOSEN)]
dyn["ngay"] = pd.to_datetime(dyn["snapshot_date"]).dt.strftime("%d/%m")
wide = dyn.pivot_table(index="ngay", columns="site_name", values="pct_discounted", sort=False).reset_index()
last = dyn[dyn["snapshot_date"] == dyn["snapshot_date"].max()].sort_values("pct_discounted")
ui.section("Khuyến mãi", "tỉ lệ sản phẩm đang giảm giá và mức giảm", 2)
left, right = st.columns([3, 2], gap="medium")
with left:
    with ui.card(height="stretch"):
        if len(last) >= 2:
            ui.card_title(f"{last.iloc[-1].site_name} giảm giá nhiều sản phẩm nhất ({ui.pct(last.iloc[-1].pct_discounted, 0)}), "
                          f"{last.iloc[0].site_name} ít nhất ({ui.pct(last.iloc[0].pct_discounted, 0)})",
                          "Tỉ lệ sản phẩm đang giảm giá theo ngày, mỗi đường là một siêu thị")
        sites = [s for s in ui.SUPERMARKETS if s in wide.columns]
        frac = wide.copy()                         # tỉ lệ 0–1 -> định dạng "percent" kiểu Việt Nam (22,6%)
        frac[sites] = (frac[sites] / 100).round(4)
        ui.chart({
            "dataset": {"source": frac},
            "legend": {"top": 0, "icon": "roundRect", "itemWidth": 12, "itemHeight": 4},
            "grid": {"left": 8, "right": 16, "top": 36, "bottom": 8, "containLabel": True},
            "tooltip": {"trigger": "axis", "valueFormatter": "percent"},
            "xAxis": {"type": "category", "boundaryGap": False},
            "yAxis": {"type": "value", "axisLabel": {"formatter": "percent"}},
            "series": [{"type": "line", "name": s, "encode": {"x": "ngay", "y": s}, "symbolSize": 5,
                        "lineStyle": ui.site_line(s), "itemStyle": {"color": ui.site_color(s)},
                        "emphasis": {"focus": "series"}} for s in sites],
        }, height=320, alt="Tỉ lệ sản phẩm đang giảm giá theo ngày của các siêu thị")

with right:
    with ui.card(height="stretch"):
        promo = q(f"select discount_tier, site_name, count(*) as n from marts.mart_promotion f where {LCOND} "
                  "group by 1, 2 order by 1", *LPAR)
        promo = promo[promo["site_name"].isin(CHOSEN)].groupby("discount_tier", as_index=False)["n"].sum()
        promo["tier"] = promo["discount_tier"].str[3:].map(lambda s: "Giảm " + s)
        top_tier = promo.loc[promo["n"].idxmax()]
        ui.card_title(f"{ui.pct(100 * top_tier.n / promo['n'].sum(), 0)} sản phẩm khuyến mãi ở mức "
                      f"{top_tier.tier.lower()}", f"{ui.num(promo['n'].sum())} sản phẩm đang giảm giá, chia theo mức giảm")
        ui.chart(ui.donut(promo[["tier", "n"]], "tier", "n", colors=ui.ordinal_colors(),
                          center_text=ui.num(promo["n"].sum()) + "\nsản phẩm"),
                 height=320, alt="Cơ cấu sản phẩm khuyến mãi theo mức giảm")

deals = q(f"""select f.product_name, f.site_name, f.price_vnd, f.list_price_vnd, f.discount_pct, f.product_url,
                     f.category_name as meta, i.image_url
              from marts.mart_promotion f join marts.dim_product_image i using (product_key)
              where {LCOND} and f.price_vnd >= 10000
              order by f.discount_pct desc, f.discount_vnd desc limit 400""", *LPAR)
deals = deals[deals["site_name"].isin(CHOSEN)].drop_duplicates("product_name")
deals = deals.groupby("site_name", group_keys=False).head(2).sort_values("discount_pct", ascending=False)
with ui.card():
    ui.card_title("Ưu đãi sâu nhất của mỗi siêu thị",
                  "Tối đa 2 sản phẩm mỗi siêu thị, giá bán từ 10.000đ")
    ui.product_cards(deals, limit=10)

# ---------------------------------------------------------------- nhóm hàng
cmp_ = q(f"""select category_name, site_name, product_count, discounted_share_pct, sort_order
            from marts.mart_category_compare f where {LCOND} order by sort_order""", *LPAR)
cmp_ = cmp_[cmp_["site_name"].isin(CHOSEN)]
ui.section("Nhóm hàng", "độ rộng chủng loại và mức khuyến mãi theo nhóm", 3)
tot = cmp_.groupby("category_name")["product_count"].sum().sort_values(ascending=False)
with ui.card():
    ui.card_title(f"{tot.index[0]} và {tot.index[1]} là hai nhóm nhiều sản phẩm nhất",
                  "Số sản phẩm theo nhóm hàng, cột chồng theo siêu thị", click="Bấm để xem sản phẩm giảm giá")
    w2 = (cmp_.pivot_table(index=["sort_order", "category_name"], columns="site_name", values="product_count")
          .reset_index().drop(columns="sort_order"))
    sites = [s for s in ui.SITES if s in w2.columns]
    spec = ui.hbar_sites(w2, "category_name", sites, stack=True)
    for s in spec["series"]:
        s.update({"selectedMode": "single", "cursor": "pointer",
                  "select": {"itemStyle": {"borderColor": ui.T("ink"), "borderWidth": 2}}})
    st_cat = ui.chart(spec, height=70 + 24 * len(w2), alt="Số sản phẩm theo nhóm hàng của từng siêu thị",
                      key=ui.dkey("tq_cat_bar"), on_select="rerun")
    sel = (st_cat or {}).get("selection", {}).get("selected") or []
    if sel and sel[0].get("data_indices"):                     # drill-down: nhóm hàng x siêu thị vừa bấm
        p_cat = w2["category_name"].iloc[int(sel[0]["data_indices"][0])]
        p_site = sel[0].get("series_name")
        pr = q(f"""select f.product_name, f.site_name, f.price_vnd, f.list_price_vnd, f.discount_pct, i.image_url,
                          f.product_url from marts.mart_promotion f left join marts.dim_product_image i using (product_key)
                   where f.category_name = ? and f.site_name = ? and {LCOND}
                   order by f.discount_pct desc""", p_cat, p_site, *LPAR)
        st.html(f"<p class='ds-h' style='margin-top:6px'>{ui.esc(p_cat)} tại {ui.esc(p_site)}: {ui.num(len(pr))} sản phẩm "
                "đang giảm giá</p>")
        ui.drill_chips([(f"{p_cat} tại {p_site}", "tq_cat_bar")])
        if len(pr):
            ui.product_cards(pr, limit=12, show_site=False)
        else:
            st.caption("Không có sản phẩm nào của nhóm này đang giảm giá.")

hm = cmp_.copy()
top = hm.sort_values("discounted_share_pct", ascending=False).iloc[0]
with ui.card():
    ui.card_title(f"Khuyến mãi dày nhất: {top.category_name} tại {top.site_name} ({ui.pct(top.discounted_share_pct, 0)} "
                  "sản phẩm đang giảm giá)", "Tỉ lệ sản phẩm đang giảm giá theo nhóm hàng và siêu thị – ô càng đậm càng "
                  "nhiều khuyến mãi; ô trống = siêu thị không bán nhóm đó")
    hm["label"] = hm["discounted_share_pct"].map(lambda v: ui.pct(v, 0))
    hm["fg"] = hm["discounted_share_pct"].map(lambda v: ui.T("on_high") if v >= 45 else ui.T("text"))
    order = hm.drop_duplicates("category_name").sort_values("sort_order")["category_name"].tolist()
    ys = [s for s in ui.SITES if s in set(hm["site_name"])]
    ui.chart({
        "tooltip": {"formatter": "{b}"},
        "grid": {"left": 8, "right": 8, "top": 8, "bottom": 70, "containLabel": True},
        "xAxis": {"type": "category", "data": order, "axisLabel": {"interval": 0, "rotate": 30}},
        "yAxis": {"type": "category", "data": ys},
        "visualMap": {"min": 0, "max": float(max(hm["discounted_share_pct"].max(), 1)), "calculable": True,
                      "orient": "horizontal", "left": "center", "bottom": 0, "itemHeight": 240,
                      "inRange": {"color": ui.sequential_colors()}, "dimension": 2, "text": ["nhiều", "ít"]},
        "series": [{"type": "heatmap", "data": [
            {"value": [order.index(r.category_name), ys.index(r.site_name), int(round(r.discounted_share_pct))],
             "name": f"{r.category_name} · {r.site_name}: {r.label} ({r.product_count} sản phẩm)",
             "label": {"color": r.fg}} for r in hm.itertuples()],
            "label": {"show": True, "formatter": "{@[2]}%", "fontSize": 11},
            "itemStyle": {"borderWidth": 2, "borderColor": ui.T("card"), "borderRadius": 4}}],
    }, height=170 + 40 * len(ys), alt="Tỉ lệ sản phẩm đang giảm giá theo nhóm hàng và siêu thị")

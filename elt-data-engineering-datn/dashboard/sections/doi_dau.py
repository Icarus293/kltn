"""Hai siêu thị: đặt hai nơi cạnh nhau – các chỉ số đối xứng hai bên kèm chênh lệch, so giá trên sản phẩm GIỐNG
NHAU ở cả hai nơi (mart_product_match) và chênh lệch theo nhóm hàng."""

import pandas as pd
import streamlit as st

import ui
from data import q


def _v(df, site, col):
    s = df.loc[df["site"] == site, col]
    return float(s.iloc[0]) if len(s) and pd.notna(s.iloc[0]) else None


def render():
    present = q("select distinct site_name from marts.mart_category_compare")["site_name"].tolist()
    options = [s for s in ui.SUPERMARKETS if s in present]
    c1, c2 = st.columns(2)
    a = c1.selectbox("Siêu thị thứ nhất", options, index=0, key="vs_a")
    rest = [s for s in options if s != a]
    b = c2.selectbox("Siêu thị thứ hai", rest, index=min(1, len(rest) - 1), key="vs_b")
    ca, cb = ui.SITE_CODE[a], ui.SITE_CODE[b]
    col_a, col_b = ui.site_color(a), ui.site_color(b)

    cmp_ = q("""select * from marts.mart_category_compare t
                where snapshot_date = (select max(snapshot_date) from marts.mart_category_compare x where x.site = t.site)""")
    dyn = q("select site, avg(pct_price_changed) as chg, avg(pct_discounted) as disc from marts.mart_price_dynamics group by 1")
    promo = q("""select site, avg(discount_pct) as avg_disc from marts.mart_promotion t
                 where snapshot_date = (select max(snapshot_date) from marts.mart_promotion x where x.site = t.site)
                 group by 1""")
    epi = q("select site, median(duration_days) as dur from marts.mart_promo_episode where is_complete group by 1")
    match = q("""
        select x.group_id, x.product_name as name_a, y.product_name as name_b, x.price_vnd as price_a,
               y.price_vnd as price_b, x.category_group, ia.image_url as img_a, ib.image_url as img_b,
               x.discount_pct as disc_a, y.discount_pct as disc_b
        from marts.mart_product_match x
        join marts.mart_product_match y on y.group_id = x.group_id and y.site = ?
        left join marts.dim_product_image ia on ia.product_key = x.product_key
        left join marts.dim_product_image ib on ib.product_key = y.product_key
        where x.site = ? and x.price_vnd is not null and y.price_vnd is not null""", cb, ca)
    # mỗi nhóm giữ một cặp (giá thấp nhất mỗi bên); bỏ cặp lệch hơn 3 lần (gần như chắc chắn ghép nhầm)
    match = (match.sort_values(["price_a", "price_b"]).drop_duplicates("group_id"))
    match["gap"] = (match["price_a"] / match["price_b"] - 1) * 100        # > 0: A cao hơn B
    match = match[(match["price_a"] / match["price_b"]).between(1 / 3, 3)]
    lower_a = int((match["price_a"] < match["price_b"]).sum())
    lower_b = int((match["price_b"] < match["price_a"]).sum())
    equal = len(match) - lower_a - lower_b

    rows = [  # nhãn, A, B, định dạng, đơn vị chênh lệch
        ("Số sản phẩm", cmp_.loc[cmp_.site == ca, "product_count"].sum(), cmp_.loc[cmp_.site == cb, "product_count"].sum(),
         ui.num, "pct"),
        ("Số nhóm hàng", cmp_.loc[cmp_.site == ca, "category_group"].nunique(),
         cmp_.loc[cmp_.site == cb, "category_group"].nunique(), ui.num, "abs"),
        ("Tỉ lệ đang giảm giá (trung bình các ngày)", _v(dyn, ca, "disc"), _v(dyn, cb, "disc"), lambda x: ui.pct(x, 1), "pt"),
        ("Mức giảm trung bình", _v(promo, ca, "avg_disc"), _v(promo, cb, "avg_disc"), lambda x: ui.pct(x, 1), "pt"),
        ("Sản phẩm giống nhau có giá thấp hơn", lower_a, lower_b, ui.num, "abs"),
        ("Độ dài trung vị một đợt khuyến mãi", _v(epi, ca, "dur"), _v(epi, cb, "dur"), lambda x: ui.num(x, 1) + " ngày", "abs1"),
        ("Tỉ lệ sản phẩm đổi giá mỗi ngày", _v(dyn, ca, "chg"), _v(dyn, cb, "chg"), lambda x: ui.pct(x, 1), "pt"),
    ]
    lines = []
    for label, va, vb, fmt, unit in rows:
        va, vb = (0 if va is None else va), (0 if vb is None else vb)
        top = max(va, vb) or 1
        diff = va - vb
        dtxt = {"pct": ui.pct(100 * diff / vb, 0, sign=True) if vb else "–", "pt": ui.num(diff, 1, ) + " điểm %",
                "abs": ui.num(diff), "abs1": ui.num(diff, 1)}[unit]
        if unit in ("pt", "abs", "abs1") and diff > 0:
            dtxt = "+" + dtxt
        lines.append(f"""<div class='fr'><div class='sa'><span class='val'>{fmt(va)}</span>
          <div class='br l'><i style='width:{100 * va / top:.0f}%;background:{col_a}'></i></div></div>
          <div class='lb'>{ui.esc(label)}<small>chênh lệch {ui.esc(a.split()[0])} – {ui.esc(b.split()[0])}: {dtxt}</small></div>
          <div class='sb'><div class='br'><i style='width:{100 * vb / top:.0f}%;background:{col_b}'></i></div>
          <span class='val'>{fmt(vb)}</span></div></div>""")
    st.html(f"""<style>
    .fo{{border:1px solid var(--line);border-radius:12px;overflow:hidden;background:var(--card);margin-top:6px}}
    .fh{{display:grid;grid-template-columns:1fr 1fr;border-bottom:1px solid var(--line)}}
    .fh .sd{{display:flex;align-items:center;gap:14px;padding:18px 22px;border-top:4px solid}}
    .fh .sd.b{{flex-direction:row-reverse;text-align:right;border-left:1px solid var(--line)}}
    .fh .nm{{font-size:20px;font-weight:800;color:var(--ink);line-height:1.2}}
    .fh .nm small{{display:block;font-size:12.5px;font-weight:400;color:var(--subtle)}}
    .fr{{display:grid;grid-template-columns:1fr 260px 1fr;align-items:center;padding:10px 22px;border-top:1px solid var(--line2)}}
    .fr:first-of-type{{border-top:none}}
    .fr .lb{{text-align:center;font-size:13px;font-weight:600;color:var(--text);line-height:1.3}}
    .fr .lb small{{display:block;font-weight:400;color:var(--subtle);font-size:11.5px;margin-top:1px}}
    .fr .sa,.fr .sb{{display:flex;align-items:center;gap:12px}}
    .fr .val{{font-size:17px;font-weight:700;min-width:96px;color:var(--ink);font-variant-numeric:tabular-nums}}
    .fr .sb .val{{text-align:right}}
    .fr .br{{flex:1;height:8px;background:var(--line2);border-radius:4px;overflow:hidden;display:flex}}
    .fr .br.l{{justify-content:flex-end}} .fr .br i{{display:block;height:100%;border-radius:4px}}
    </style><div class='fo'><div class='fh'>
      <div class='sd' style='border-top-color:{col_a}'>{ui.brand_mark(a, 56)}
        <div class='nm'>{ui.esc(a)}<small>{ui.esc(ui.SITE_TAGLINE[a])}</small></div></div>
      <div class='sd b' style='border-top-color:{col_b}'>{ui.brand_mark(b, 56)}
        <div class='nm'>{ui.esc(b)}<small>{ui.esc(ui.SITE_TAGLINE[b])}</small></div></div></div>
      {''.join(lines)}</div>""")
    st.caption("Lần thu thập mới nhất của mỗi siêu thị; tỉ lệ giảm giá và đổi giá là trung bình các ngày.")

    if match.empty:
        st.info("Hai siêu thị chưa có sản phẩm nào ghép được với nhau.")
        return
    med = match["gap"].median()
    lower = a if med < 0 else b
    left, right = st.columns([1, 1.6], gap="medium")
    with ui.card(parent=left, height="stretch"):
        ui.card_title(f"{lower} có giá thấp hơn ở {ui.pct(100 * max(lower_a, lower_b) / len(match), 0)} sản phẩm giống "
                      f"nhau; chênh lệch trung vị {ui.pct(abs(med), 1)}", f"{ui.num(len(match))} sản phẩm có ở cả hai nơi")
        ui.chart({
            "tooltip": {"trigger": "item", "formatter": "{b}: {c} sản phẩm ({d}%)"},
            "legend": {"bottom": 0, "icon": "circle"},
            "series": [{"type": "pie", "radius": ["52%", "74%"], "center": ["50%", "44%"], "padAngle": 1.5,
                        "itemStyle": {"borderRadius": 4},
                        "label": {"show": True, "position": "inside", "formatter": "{d}%", "color": "#fff",
                                  "fontWeight": "bold"},
                        "data": [{"name": f"{a} thấp hơn", "value": lower_a, "itemStyle": {"color": col_a}},
                                 {"name": "Bằng giá", "value": equal, "itemStyle": {"color": "#A1A1AA"}},
                                 {"name": f"{b} thấp hơn", "value": lower_b, "itemStyle": {"color": col_b}}]}],
            "graphic": [{"type": "text", "left": "center", "top": "38%",
                         "style": {"text": ui.num(len(match)) + "\nsản phẩm", "fontSize": 15, "fontWeight": "bold",
                                   "fill": ui.T("muted"), "align": "center"}}],
        }, height=300, alt=f"Tỉ lệ sản phẩm giống nhau có giá thấp hơn giữa {a} và {b}")

    with ui.card(parent=right, height="stretch"):
        ui.card_title("Các sản phẩm chênh lệch giá lớn nhất", "Ba sản phẩm mỗi chiều · nền tô màu = bên có giá thấp hơn")
        big = pd.concat([match.nsmallest(3, "gap"), match.nlargest(3, "gap")])
        out = []

        def side(name, img, price, disc, low):
            im = (f"<img src='{ui.esc(img)}' referrerpolicy='no-referrer'>" if isinstance(img, str) else "")
            return (f"<div class='ps{' lo' if low else ''}'><div class='pi'>{im}</div><div><div class='pn'>{ui.esc(name)}</div>"
                    f"<div class='pp'>{ui.vnd(price)}{f' <small>−{disc:.0f}%</small>' if disc and disc >= 1 else ''}</div>"
                    f"</div></div>")
        for r in big.itertuples():
            a_low = r.price_a < r.price_b
            pct_lower = (1 - min(r.price_a, r.price_b) / max(r.price_a, r.price_b)) * 100
            out.append(f"<div class='pr2'>{side(r.name_a, r.img_a, r.price_a, r.disc_a, a_low)}"
                       f"<div class='gp'>{'◀' if a_low else '▶'} {ui.num(pct_lower, 0)}%<br><small>thấp hơn</small></div>"
                       f"{side(r.name_b, r.img_b, r.price_b, r.disc_b, not a_low)}</div>")
        st.html("<style>.pr2{display:grid;grid-template-columns:1fr 64px 1fr;gap:8px;align-items:center;padding:6px 0;"
                "border-bottom:1px solid var(--line2)}.ps{display:flex;gap:10px;align-items:center;padding:6px;border-radius:8px}"
                ".ps.lo{background:var(--hl)}.pi{width:44px;height:44px;flex:none;display:flex;align-items:center;"
                "justify-content:center}.pi img{max-width:44px;max-height:44px;object-fit:contain}.pn{font-size:12px;"
                "line-height:1.3;color:var(--text);display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;"
                "overflow:hidden}.pp{font-weight:700;font-size:13.5px;color:var(--ink)}.pp small{color:var(--subtle);font-weight:500}"
                ".gp{text-align:center;font-weight:700;font-size:14px;color:var(--down);line-height:1.2}"
                ".gp small{font-size:10.5px;font-weight:500;color:var(--subtle)}</style>" + "".join(out))

    cats = q("select category_group, category_name from marts.dim_category")
    g = (match.groupby("category_group").agg(gap=("gap", "median"), n=("gap", "size")).reset_index()
         .merge(cats, on="category_group").query("n >= 3").sort_values("gap"))
    with ui.card():
        if len(g):
            lo, hi = g.iloc[0], g.iloc[-1]
            ui.card_title(f"Chênh lệch lớn nhất ở {hi.category_name if abs(hi.gap) >= abs(lo.gap) else lo.category_name}",
                          f"Chênh lệch giá trung vị trên sản phẩm giống nhau, theo nhóm hàng (số trong ngoặc = số sản "
                          f"phẩm) · thanh sang trái: {a} thấp hơn · sang phải: {b} thấp hơn")
        ui.chart({
            "grid": {"left": 8, "right": 36, "top": 8, "bottom": 8, "containLabel": True},
            "tooltip": {"trigger": "item"},
            "xAxis": {"type": "value", "axisLabel": {"formatter": "{value}%"}},
            "yAxis": {"type": "category", "data": [f"{r.category_name} ({r.n})" for r in g.itertuples()],
                      "axisTick": {"show": False}},
            "series": [{"type": "bar", "barWidth": 12,
                        "data": [ui.vn_item(round(float(r.gap), 1), ui.pct(r.gap, 1, sign=True),
                                            f"{ui.esc(r.category_name)}: chênh lệch trung vị "
                                            f"<b>{ui.pct(r.gap, 1, sign=True)}</b> ({r.n} sản phẩm)",
                                            itemStyle={"color": col_a if r.gap < 0 else col_b, "borderRadius": 3},
                                            label={"position": "left" if r.gap < 0 else "right"})
                                 for r in g.itertuples()],
                        "label": {"show": True, "color": ui.T("muted")}}],
        }, height=70 + 26 * len(g), alt="Chênh lệch giá theo nhóm hàng giữa hai siêu thị")

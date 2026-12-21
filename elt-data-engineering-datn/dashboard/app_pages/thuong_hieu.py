"""Phân tích từng siêu thị: chân dung một siêu thị, đọc từ trên xuống như một bản tin (bố cục infographic).

  Đầu trang  nền chuyển màu theo thương hiệu + logo mờ; nút mở website, 3 popover (lịch thu thập, từng lần thu thập,
             nhóm hàng)
  01 Tóm tắt         câu tóm tắt tự sinh từ số liệu + ô số liệu có xu hướng theo ngày
  02 Giá so với nơi khác  "rẻ nhất ở nhóm nào" – CHỈ trên sản phẩm giống nhau (mart_product_match), từng thẻ một nhóm;
                     tra cứu từng sản phẩm: chọn nhóm -> biểu đồ điểm + bảng có ảnh
  03 Khuyến mãi      mức giảm, nhóm hàng giảm giá nhiều, sản phẩm giảm sâu nhất (có ảnh)
  04 Nhịp độ giá     tăng / giảm giá theo ngày, lịch khuyến mãi theo nhóm hàng
  05 Danh mục        cơ cấu nhóm hàng, sản phẩm mới xuất hiện
"""

import pandas as pd
import streamlit as st

import ui
from data import LATEST, q, selected_snapshot

present = q("select distinct site_name from marts.mart_category_compare")["site_name"].tolist()
options = [s for s in ui.SUPERMARKETS if s in present]
# ?site=<mã> (từ thẻ siêu thị ở trang khác) chỉ áp dụng khi nó MỚI đổi – để không đè lựa chọn của người dùng
qp = st.query_params.get("site")
if qp in ui.SITE_NAME and qp != st.session_state.get("_th_qp") and ui.SITE_NAME[qp] in options:
    st.session_state["brand_site"] = ui.SITE_NAME[qp]
ui.page_header("Phân tích từng siêu thị")
site = st.segmented_control("Siêu thị", options, default=options[0], key="brand_site",
                            label_visibility="collapsed") or options[0]
st.query_params["site"] = st.session_state["_th_qp"] = ui.SITE_CODE[site]
code, color = ui.SITE_CODE[site], ui.site_color(site)

# ---------------------------------------------------------------- dữ liệu (theo ngày ở lịch dữ liệu; mặc định mới nhất)
cmp_all = q("select * from marts.mart_category_compare")
cmp_all["snapshot_date"] = pd.to_datetime(cmp_all["snapshot_date"])
SNAP = selected_snapshot()
site_days = set(cmp_all.loc[cmp_all["site"] == code, "snapshot_date"].dt.date)
if SNAP != LATEST and SNAP in site_days:
    day = pd.Timestamp(SNAP)
else:
    if SNAP != LATEST:
        st.warning(f"{site} không có dữ liệu ngày {SNAP:%d/%m/%Y} – đang hiển thị lần thu thập mới nhất.",
                   icon=":material/event_busy:")
    day = cmp_all.loc[cmp_all["site"] == code, "snapshot_date"].max()
mine = cmp_all[(cmp_all["site"] == code) & (cmp_all["snapshot_date"] == day)]
last_day = day
dyn = q("select * from marts.mart_price_dynamics where site = ? and snapshot_date <= ? order by snapshot_date",
        code, day.date())
dyn_all = q("""select site, pct_discounted from marts.mart_price_dynamics t
               where snapshot_date = (select max(snapshot_date) from marts.mart_price_dynamics x
                                      where x.site = t.site and x.snapshot_date <= ?)""", day.date())
promo = q("""select m.*, i.image_url from marts.mart_promotion m left join marts.dim_product_image i using (product_key)
             where m.site = ? and m.snapshot_date = ?
             order by m.discount_pct desc, m.discount_vnd desc""", code, day.date())
info = q("select * from marts.dim_site where site = ?", code).iloc[0]
n_prod = int(mine["product_count"].sum())
n_disc = int(mine["discounted_count"].sum())
share = 100 * n_disc / n_prod if n_prod else 0
market_share = dyn_all["pct_discounted"].median()

# ---------------------------------------------------------------- đầu trang
days_site = (cmp_all[cmp_all["site"] == code].groupby("snapshot_date")
             .agg(n=("product_count", "sum"), km=("discounted_count", "sum")).reset_index())
days_site["rate"] = 100 * days_site["km"] / days_site["n"]
st.html(f"""<style>
.st-key-bh{{position:relative;overflow:hidden;border-radius:22px;border:1px solid var(--line);gap:14px;
  background:radial-gradient(130% 160% at 0% 0%,{ui.tint(color, .2)} 0%,var(--card) 58%);padding:26px 30px 20px 34px}}
.st-key-bh:before{{content:'';position:absolute;left:0;top:0;bottom:0;width:6px;background:{color}}}
.st-key-bh .wm{{position:absolute;right:-50px;top:-40px;width:320px;opacity:.07;transform:rotate(-12deg);
  pointer-events:none;transition:transform 1.2s cubic-bezier(.22,1,.36,1)}}
.st-key-bh:hover .wm{{transform:rotate(-4deg) scale(1.05)}}
.bh-in{{position:relative;display:flex;gap:22px;align-items:center}}
.bh-in .ds-mark{{box-shadow:0 12px 26px rgba(0,0,0,.14);transition:transform .45s cubic-bezier(.22,1,.36,1)}}
.bh-in .ds-mark:hover{{transform:rotate(-7deg) scale(1.08)}}
.bh-in h2{{font-size:34px;font-weight:800;color:var(--ink);margin:0;line-height:1.15;padding:0;letter-spacing:-.02em}}
.bh-in p{{font-size:14.5px;color:var(--muted);margin:4px 0 0}}
.st-key-bh_act{{position:relative}}
.st-key-bh_act button,.st-key-bh_act a{{border-radius:999px!important;background:var(--card)!important;
  transition:transform .2s,box-shadow .2s}}
.st-key-bh_act button:hover,.st-key-bh_act a:hover{{transform:translateY(-2px);box-shadow:0 8px 18px rgba(60,30,15,.12)}}
</style>""")
with st.container(key="bh"):
    st.html(f"""<img class='wm' src='{ui.logo_url(site)}' alt=''><div class='bh-in'>{ui.brand_mark(site, 84)}
      <div><h2>{ui.esc(site)}</h2><p>{ui.esc(ui.SITE_TAGLINE[site])}</p></div></div>""")
    with st.container(horizontal=True, gap="small", key="bh_act"):
        st.link_button(info.website.replace("https://", "").rstrip("/"), info.website, icon=":material/open_in_new:",
                       help="Mở website gốc trong tab mới")
        with st.popover(f"Dữ liệu ngày {last_day:%d/%m/%Y}", icon=":material/calendar_month:"):
            st.markdown(f"**Lịch thu thập của {site}**")
            st.caption(f"{len(days_site)} lần thu thập, từ {days_site.snapshot_date.min():%d/%m} đến "
                       f"{days_site.snapshot_date.max():%d/%m/%Y}. Rê chuột lên cột để xem số sản phẩm từng ngày.")
            ui.chart({
                "grid": {"left": 4, "right": 8, "top": 30, "bottom": 4, "containLabel": True},
                "tooltip": {"trigger": "axis"},
                "xAxis": {"type": "category", "data": days_site.snapshot_date.dt.strftime("%d/%m").tolist(),
                          "axisTick": {"show": False}},
                "yAxis": {"type": "value", "splitNumber": 3},
                "series": [{"type": "bar", "name": "Sản phẩm", "data": days_site["n"].tolist(), "barWidth": "55%",
                            "itemStyle": {"color": color, "borderRadius": [4, 4, 0, 0]}}],
            }, height=230, alt=f"Số sản phẩm thu thập theo ngày của {site}")
        with st.popover(f"{len(days_site)} ngày theo dõi", icon=":material/history:"):
            st.markdown("**Số liệu từng lần thu thập**")
            st.dataframe(days_site.sort_values("snapshot_date", ascending=False), hide_index=True, width=440, column_config={
                "snapshot_date": st.column_config.DateColumn("Ngày", format="DD/MM/YYYY"),
                "n": st.column_config.NumberColumn("Sản phẩm", format="localized"),
                "km": st.column_config.NumberColumn("Đang giảm giá", format="localized"),
                "rate": st.column_config.ProgressColumn("Tỉ lệ giảm giá", format="%.1f%%", min_value=0, max_value=100)})
        with st.popover(f"{mine['category_group'].nunique()} nhóm hàng", icon=":material/category:"):
            st.markdown(f"**Các nhóm hàng tại {site}** (lần thu thập {last_day:%d/%m/%Y})")
            st.dataframe(mine.sort_values("product_count", ascending=False)[
                ["category_name", "product_count", "discounted_share_pct"]], hide_index=True, width=440, column_config={
                "category_name": "Nhóm hàng",
                "product_count": st.column_config.NumberColumn("Sản phẩm", format="localized"),
                "discounted_share_pct": st.column_config.ProgressColumn("Tỉ lệ giảm giá", format="%.0f%%",
                                                                        min_value=0, max_value=100)})

# ---------------------------------------------------------------- 01 tóm tắt
ui.section("Tóm tắt", f"Lần thu thập {last_day:%d/%m/%Y}", 1)
top_cat = mine.sort_values("discounted_share_pct", ascending=False).iloc[0]
big_cat = mine.sort_values("product_count", ascending=False).iloc[0]
compare = "cao hơn" if share > market_share else "thấp hơn"
st.html(f"<p style='font-size:15px;line-height:1.7;color:{ui.TEXT};margin:0 0 10px;max-width:980px'>"
        f"{ui.esc(site)} đang bán <b>{ui.num(n_prod)}</b> sản phẩm thuộc {mine['category_group'].nunique()} nhóm hàng, "
        f"nhiều nhất là <b>{ui.esc(big_cat.category_name)}</b> ({ui.num(big_cat.product_count)} sản phẩm). "
        f"<b>{ui.pct(share, 1)}</b> sản phẩm đang giảm giá – {compare} trung vị của 5 siêu thị ({ui.pct(market_share, 1)}); "
        f"nhóm khuyến mãi dày nhất là <b>{ui.esc(top_cat.category_name)}</b> ({ui.pct(top_cat.discounted_share_pct, 0)}).</p>")
if len(dyn):
    d = dyn.iloc[-1]
    ui.kpi_tiles([
        dict(label="Sản phẩm", value=ui.num(d.n_products), spark=dyn["n_products"].tolist(), color=color,
             sub=f"{len(dyn)} ngày có so sánh"),
        dict(label="Tỉ lệ đang giảm giá", value=ui.pct(d.pct_discounted, 1), spark=dyn["pct_discounted"].tolist(),
             color=color, sub=f"trung vị 5 siêu thị: {ui.pct(market_share, 1)}"),
        dict(label="Mức giảm trung bình", value=ui.pct(promo["discount_pct"].mean(), 1),
             sub=f"trên {ui.num(len(promo))} sản phẩm đang giảm"),
        dict(label="Đổi giá so với lần trước", value=ui.num(d.n_price_changed), spark=dyn["n_price_changed"].tolist(),
             color=color, sub=f"<span class='ds-up'>▲ {ui.num(d.n_price_up)}</span> · "
                              f"<span class='ds-down'>▼ {ui.num(d.n_price_down)}</span>"),
    ])

# ---------------------------------------------------------------- 02 giá so với nơi khác (cùng sản phẩm)
m = q("""select x.group_id, x.site, x.product_name, x.price_vnd, x.category_group, c.category_name, i.image_url
         from marts.mart_product_match x join marts.dim_category c using (category_group)
         left join marts.dim_product_image i using (product_key)
         where x.price_vnd is not null and x.group_id in (select group_id from marts.mart_product_match where site = ?)""",
      code)
m = m.sort_values("price_vnd").drop_duplicates(["group_id", "site"])
mine_m = m[m["site"] == code].set_index("group_id")
others = m[m["site"] != code].groupby("group_id")["price_vnd"].min()
cmpm = mine_m.join(others.rename("other"), how="inner")
cmpm["cheapest"] = cmpm["price_vnd"] <= cmpm["other"]
cmpm["gap"] = (cmpm["price_vnd"] / cmpm["other"] - 1) * 100
ui.section("Giá so với siêu thị khác", "chỉ so sản phẩm giống nhau (cùng thương hiệu, loại, quy cách)", 2)
if cmpm.empty:
    st.caption("Chưa có sản phẩm ghép được với siêu thị khác.")
else:
    with ui.card():
        ui.card_title(f"{site} có giá thấp nhất ở {ui.pct(100 * cmpm['cheapest'].mean(), 0)} trong "
                      f"{ui.num(len(cmpm))} sản phẩm cũng bán ở siêu thị khác",
                      f"Mỗi thẻ là một nhóm hàng (từ 5 sản phẩm so được): tỉ lệ sản phẩm {site} có giá thấp nhất (gồm "
                      "bằng giá) và chênh lệch trung vị so với nơi rẻ nhất còn lại. Ảnh: sản phẩm rẻ hơn nhiều nhất.")
        by = (cmpm.reset_index().groupby("category_name")
              .agg(n=("cheapest", "size"), rate=("cheapest", "mean"), gap=("gap", "median")).query("n >= 5")
              .sort_values("rate", ascending=False))
        cards = []
        for cat, r in by.iterrows():
            ex = cmpm[(cmpm["category_name"] == cat) & cmpm["cheapest"]].sort_values("gap").head(1)
            img = (f"<img src='{ui.esc(ex.iloc[0].image_url)}' referrerpolicy='no-referrer' alt=''>"
                   if len(ex) and isinstance(ex.iloc[0].image_url, str) else "")
            ex_name = ui.esc(ex.iloc[0].product_name) if len(ex) else "–"
            cls = "ds-down" if r.gap < 0 else ("ds-up" if r.gap > 0 else "")
            cards.append(f"""<div class='bf'><div class='tx'><div class='c'>{ui.esc(cat)}</div>
              <div class='v'>{ui.pct(100 * r.rate, 0)}</div><div class='s'>giá thấp nhất ở {int(round(r.rate * r.n))}/{int(r.n)} sản phẩm</div>
              <div class='tr'><i style='width:{100 * r.rate:.0f}%;background:{color}'></i></div>
              <div class='g'>Chênh lệch trung vị: <span class='{cls}'>{ui.pct(r.gap, 1, sign=True)}</span></div>
              <div class='e' title='{ex_name}'>Ví dụ: {ex_name}</div></div><div class='im'>{img}</div></div>""")
        st.html("""<style>.bfs{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px}
          .bf{display:flex;gap:12px;border:1px solid var(--line);border-radius:12px;padding:14px 14px 12px;background:var(--card);
            transition:transform .25s cubic-bezier(.22,1,.36,1),box-shadow .25s,border-color .25s}
          .bf:hover{transform:translateY(-4px);box-shadow:0 14px 28px rgba(60,30,15,.12);border-color:var(--faint)}
          .bf .im img{transition:transform .35s cubic-bezier(.22,1,.36,1)}.bf:hover .im img{transform:scale(1.15) rotate(-3deg)}
          .bf .tr i{transition:width .6s cubic-bezier(.22,1,.36,1)}
          .bf .tx{flex:1;min-width:0}.bf .c{font-size:13px;font-weight:600;color:var(--text)}
          .bf .v{font-size:26px;font-weight:700;color:var(--ink);line-height:1.2;margin-top:2px}
          .bf .s,.bf .g,.bf .e{font-size:12px;color:var(--subtle)}.bf .e{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:2px}
          .bf .tr{height:6px;background:var(--line2);border-radius:4px;margin:8px 0 6px;overflow:hidden}.bf .tr i{display:block;height:100%}
          .bf .im{width:84px;flex:none;display:flex;align-items:center;justify-content:center}
          .bf .im img{max-width:84px;max-height:96px;object-fit:contain}</style><div class='bfs'>""" + "".join(cards) + "</div>")

    # tra cứu từng sản phẩm: chọn nhóm hàng -> thanh hai chiều (% chênh lệch so với nơi rẻ nhất còn lại, âm = rẻ hơn)
    # bấm một thanh -> thẻ chi tiết bên phải (ảnh, giá tại đây và ở siêu thị rẻ nhất kia); bảng đầy đủ trong mục thu gọn
    best_other = m[m["site"] != code].drop_duplicates("group_id").set_index("group_id")["site"]   # m đã sắp theo giá
    cmpm["other_site"] = best_other.reindex(cmpm.index).map(ui.SITE_NAME)
    with ui.card():
        ui.card_title("Tra cứu từng sản phẩm",
                      f"Mỗi thanh là một sản phẩm, đo chênh lệch giá của {site} so với siêu thị rẻ nhất còn lại: "
                      "thanh xanh hướng trái = rẻ hơn, thanh cam hướng phải = đắt hơn.", click="Bấm để xem chi tiết")
        cats = by.index.tolist() or sorted(cmpm["category_name"].unique())
        sel = st.pills("Nhóm hàng", cats, default=cats[0], key="th_cmp_cat", label_visibility="collapsed") or cats[0]
        sub = cmpm[cmpm["category_name"] == sel].sort_values("gap").reset_index()   # rẻ hơn nhiều nhất ở trên cùng
        n_cheap, n_all = int(sub["cheapest"].sum()), len(sub)
        st.html(f"<p class='ds-sub' style='font-size:14px;color:var(--text)'>Nhóm <b>{ui.esc(sel)}</b>: {site} rẻ nhất "
                f"hoặc bằng giá ở <b>{n_cheap}/{n_all}</b> sản phẩm, chênh lệch trung vị "
                f"<b class='{'ds-down' if sub['gap'].median() < 0 else 'ds-up'}'>{ui.pct(sub['gap'].median(), 1, sign=True)}</b>.</p>")
        c1, c2 = st.columns([1.7, 1], gap="medium")
        with c1:
            lim = max(abs(sub["gap"].min()), abs(sub["gap"].max()), 5) * 1.15
            short = [n if len(n) <= 34 else n[:33] + "…" for n in sub["product_name"]]
            # nhãn / tooltip viết sẵn kiểu Việt Nam (−12,5%) cho từng thanh
            data = [ui.vn_item(round(float(v), 1), ui.pct(v, 1, sign=True),
                               f"{ui.esc(n)}<br/>Chênh lệch: <b>{ui.pct(v, 1, sign=True)}</b>",
                               itemStyle={"color": ui.PRICE["down"] if v <= 0 else ui.PRICE["up"],
                                          "borderRadius": [4, 0, 0, 4] if v <= 0 else [0, 4, 4, 0]},
                               label={"position": "left" if v < 0 else "right"})
                    for v, n in zip(sub["gap"], sub["product_name"])]
            spec = {
                "grid": {"left": 8, "right": 56, "top": 8, "bottom": 8, "containLabel": True},
                "tooltip": {"trigger": "item"},
                "xAxis": {"type": "value", "min": -lim, "max": lim, "axisLabel": {"formatter": "{value}%"},
                          "splitLine": {"lineStyle": {"type": "dashed"}}},
                "yAxis": {"type": "category", "data": short, "axisTick": {"show": False}, "inverse": True,
                          "axisLine": {"show": False}, "axisLabel": {"width": 230, "overflow": "truncate"}},
                "series": [{"type": "bar", "data": data, "barWidth": 12, "cursor": "pointer",
                            "selectedMode": "single", "select": {"itemStyle": {"borderColor": ui.T("ink"),
                                                                               "borderWidth": 2}},
                            "label": {"show": True, "position": "right", "color": ui.T("muted"), "fontSize": 11},
                            "markLine": {"silent": True, "symbol": "none", "label": {"show": False},
                                         "lineStyle": {"color": ui.T("ink"), "width": 1.5, "type": "solid"},
                                         "data": [{"xAxis": 0}]}}],
            }
            if n_all > 16:
                spec["dataZoom"] = [{"type": "slider", "yAxisIndex": 0, "right": 4, "width": 12, "start": 0,
                                     "end": round(100 * 16 / n_all), "brushSelect": False,
                                     "fillerColor": "rgba(216,34,49,.12)", "borderColor": "transparent"},
                                    {"type": "inside", "yAxisIndex": 0, "zoomOnMouseWheel": False,
                                     "moveOnMouseWheel": True}]
            st_bar = ui.chart(spec, height=min(16, n_all) * 26 + 40, key=f"th_gap_{code}_{sel}", on_select="rerun",
                              alt=f"Chênh lệch giá từng sản phẩm {sel} của {site} so với nơi rẻ nhất còn lại")
        with c2:
            i = ui.picked_index(st_bar)
            r = sub.iloc[i if i is not None and i < n_all else 0]
            other = r.other_site if isinstance(r.other_site, str) else "–"
            img = (f"<img src='{ui.esc(r.image_url)}' referrerpolicy='no-referrer' alt=''>"
                   if isinstance(r.image_url, str) else "<span>Website không cung cấp ảnh</span>")
            cls = "ds-down" if r.gap <= 0 else "ds-up"
            verdict = (f"{site} rẻ nhất" if r.gap < 0 else "Bằng giá nơi rẻ nhất" if r.gap == 0
                       else f"{other} rẻ hơn")
            st.html(f"""<style>.gd{{border:1px solid var(--line);border-radius:16px;overflow:hidden;background:var(--card)}}
              .gd .im{{height:170px;background:#fff;display:flex;align-items:center;justify-content:center}}
              .gd .im img{{max-height:150px;max-width:80%;object-fit:contain}}.gd .im span{{font-size:12px;color:#A1A1AA}}
              .gd .bd{{padding:14px 16px}}.gd .nm{{font-size:14.5px;font-weight:600;color:var(--ink);line-height:1.4}}
              .gd .vd{{font-size:13px;font-weight:700;margin:6px 0 10px}}
              .gd .rw{{display:flex;align-items:center;gap:10px;padding:8px 0;border-top:1px solid var(--line2);font-size:13.5px;color:var(--text)}}
              .gd .rw img{{width:24px;height:24px;border-radius:6px}}.gd .rw b{{margin-left:auto;font-size:16px;color:var(--ink)}}
              </style><div class='gd'><div class='im'>{img}</div><div class='bd'>
              <div class='nm'>{ui.esc(r.product_name)}</div>
              <div class='vd {cls}'>{verdict} · {ui.pct(r.gap, 1, sign=True)}</div>
              <div class='rw'><img src='{ui.logo_url(site)}' alt=''>{ui.esc(site)}<b>{ui.vnd(r.price_vnd)}</b></div>
              <div class='rw'>{f"<img src='{ui.logo_url(other)}' alt=''>" if other != "–" else ""}{ui.esc(other)}
                <span style='font-size:12px;color:var(--subtle)'>(rẻ nhất còn lại)</span><b>{ui.vnd(r.other)}</b></div>
              </div></div>""")
            if i is None:
                st.caption("Đang hiện sản phẩm rẻ hơn nhiều nhất · bấm thanh khác để đổi.")
        with st.expander(f"Bảng chi tiết {n_all} sản phẩm (sắp xếp, tìm kiếm được)", icon=":material/table:"):
            tbl = sub.sort_values("gap")[["image_url", "product_name", "price_vnd", "other", "other_site", "gap"]]
            st.dataframe(tbl, hide_index=True, column_config={
                "image_url": st.column_config.ImageColumn("Ảnh", width="small"),
                "product_name": st.column_config.TextColumn("Sản phẩm", width="large"),
                "price_vnd": st.column_config.NumberColumn(f"Giá tại {site}", format="localized"),
                "other": st.column_config.NumberColumn("Rẻ nhất nơi khác", format="localized"),
                "other_site": "Siêu thị đó",
                "gap": st.column_config.NumberColumn("Chênh lệch", format="%+.1f%%",
                                                     help="Âm = rẻ hơn nơi rẻ nhất còn lại")})

# ---------------------------------------------------------------- 03 khuyến mãi
ui.section("Khuyến mãi", f"{ui.num(len(promo))} sản phẩm đang giảm giá", 3)
left, right = st.columns([2, 3], gap="medium")
with left:
    with ui.card(height="stretch"):
        tier = promo.groupby("discount_tier").size().reset_index(name="n")
        tier["tier"] = "Giảm " + tier["discount_tier"].str[3:]
        main_tier = tier.loc[tier["n"].idxmax()] if len(tier) else None
        ui.card_title(f"Phần lớn ưu đãi ở mức {main_tier.tier.lower()} ({ui.pct(100 * main_tier.n / tier['n'].sum(), 0)})"
                      if main_tier is not None else "Mức giảm giá", "Sản phẩm đang giảm giá chia theo mức giảm")
        ui.chart(ui.donut(tier[["tier", "n"]], "tier", "n", colors=[ui.tint(color, a) for a in (0.3, 0.55, 0.8, 1)],
                          center_text=ui.num(len(promo)) + "\nsản phẩm"), height=300,
                 alt=f"Cơ cấu mức giảm giá của {site}")
with right:
    with ui.card(height="stretch"):
        g = mine.sort_values("discounted_share_pct")
        ui.card_title(f"{top_cat.category_name} là nhóm giảm giá dày nhất ({ui.pct(top_cat.discounted_share_pct, 0)})",
                      "Tỉ lệ sản phẩm đang giảm giá theo nhóm hàng", click="Bấm để xem sản phẩm")
        cat_state = ui.chart({
            "grid": {"left": 8, "right": 52, "top": 4, "bottom": 4, "containLabel": True},
            "tooltip": {"trigger": "item"},
            "xAxis": {"type": "value", "show": False, "max": 100},
            "yAxis": {"type": "category", "data": g["category_name"].tolist(), "axisTick": {"show": False},
                      "axisLine": {"show": False}},
            # 2 chuỗi chồng: phần màu = tỉ lệ giảm giá, phần nền = 100 - tỉ lệ; cả hai bấm được (bấm trượt vào nền
            # vẫn chọn đúng nhóm) -> drill-down xuống danh sách sản phẩm bên dưới
            "series": [{"type": "bar", "stack": "s", "name": "Tỉ lệ giảm giá",
                        "data": [ui.vn_item(round(float(v), 1), ui.pct(v, 1),
                                            f"{ui.esc(c)}: <b>{ui.pct(v, 1)}</b> sản phẩm đang giảm giá")
                                 for v, c in zip(g["discounted_share_pct"], g["category_name"])], "barWidth": 14,
                        "itemStyle": {"color": color, "borderRadius": [4, 0, 0, 4]}, "cursor": "pointer",
                        "selectedMode": "single", "select": {"itemStyle": {"color": ui.T("ink")}},
                        "label": {"show": True, "position": "right", "color": ui.T("muted")}},
                       {"type": "bar", "stack": "s", "name": "nền", "tooltip": {"show": False},
                        "data": (100 - g["discounted_share_pct"].round(1)).tolist(), "cursor": "pointer",
                        "itemStyle": {"color": ui.T("line2"), "borderRadius": [0, 4, 4, 0]},
                        "emphasis": {"itemStyle": {"color": ui.T("line")}},
                        "selectedMode": "single", "select": {"itemStyle": {"color": ui.tint(color, .25)}}}],
        }, height=max(300, 24 * len(g) + 20), alt=f"Tỉ lệ giảm giá theo nhóm hàng của {site}",
            key=ui.dkey(f"th_cat_bar_{code}"), on_select="rerun")
picked = ui.picked_index(cat_state)
pick_cat = g["category_name"].iloc[picked] if picked is not None and picked < len(g) else None
with ui.card():
    top = promo.drop_duplicates("product_name").copy()
    top["meta"] = top["category_name"]
    if pick_cat:                                   # drill-down từ biểu đồ nhóm hàng
        top = top[top["category_name"] == pick_cat]
        ui.card_title(f"{ui.num(len(top))} sản phẩm {pick_cat.lower()} đang giảm giá tại {site}",
                      "Xếp theo mức giảm, sâu nhất trước")
        ui.drill_chips([(pick_cat, f"th_cat_bar_{code}")])
        ui.product_cards(top, limit=20, show_site=False)
    else:
        ui.card_title(f"Giảm sâu nhất tại {site}", "10 sản phẩm có mức giảm cao nhất")
        ui.product_cards(top, limit=10, show_site=False)

# ---------------------------------------------------------------- 04 nhịp độ giá
ui.section("Nhịp độ giá", "so với lần thu thập trước của chính sản phẩm", 4)
if len(dyn):
    dd = dyn.assign(ngay=pd.to_datetime(dyn["snapshot_date"]).dt.strftime("%d/%m"), down=-dyn["n_price_down"])
    peak = dd.loc[dd["n_price_changed"].idxmax()]
    with ui.card():
        ui.card_title(f"Ngày đổi giá nhiều nhất: {peak.ngay} ({ui.num(peak.n_price_changed)} sản phẩm, "
                      f"{ui.pct(peak.pct_price_changed, 1)})", "Số sản phẩm tăng giá (▲, phía trên) và giảm giá (▼, phía "
                      "dưới) theo ngày")
        ui.chart({
            "legend": {"top": 0},
            "grid": {"left": 8, "right": 16, "top": 32, "bottom": 8, "containLabel": True},
            "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
            "xAxis": {"type": "category", "data": dd["ngay"].tolist(), "axisTick": {"show": False}},
            "yAxis": {"type": "value", "minInterval": 1},
            "series": [
                {"type": "bar", "name": "▲ Tăng giá", "stack": "x", "data": dd["n_price_up"].tolist(),
                 "itemStyle": {"color": ui.PRICE["up"], "borderRadius": [3, 3, 0, 0]}},
                {"type": "bar", "name": "▼ Giảm giá", "stack": "x", "data": dd["down"].tolist(),
                 "itemStyle": {"color": ui.PRICE["down"], "borderRadius": [0, 0, 3, 3]}}],
        }, height=280, alt=f"Số sản phẩm tăng và giảm giá theo ngày của {site}")
with ui.card():
    hm = cmp_all[cmp_all["site"] == code].copy()
    hm["ngay"] = hm["snapshot_date"].dt.strftime("%d/%m")
    days = [pd.Timestamp(x).strftime("%d/%m") for x in sorted(hm["snapshot_date"].unique())]
    order = hm.drop_duplicates("category_name").sort_values("sort_order")["category_name"].tolist()
    stable = (hm.groupby("category_name")["discounted_share_pct"].std().sort_values())
    ui.card_title(f"Lịch khuyến mãi: {stable.index[-1]} thay đổi nhiều nhất giữa các ngày, {stable.index[0]} ổn định nhất",
                  "Tỉ lệ sản phẩm đang giảm giá theo ngày và nhóm hàng – ô càng đậm càng nhiều khuyến mãi")
    ui.chart({
        "tooltip": {"formatter": "{b}"},
        "grid": {"left": 8, "right": 8, "top": 8, "bottom": 78, "containLabel": True},
        "xAxis": {"type": "category", "data": days},
        "yAxis": {"type": "category", "data": order[::-1]},
        "visualMap": {"min": 0, "max": float(max(hm["discounted_share_pct"].max(), 1)), "orient": "horizontal",
                      "left": "center", "bottom": 0, "itemHeight": 220, "dimension": 2, "calculable": True,
                      "inRange": {"color": [ui.T("card"), ui.tint(color, 0.45), color]}, "text": ["nhiều", "ít"]},
        "series": [{"type": "heatmap", "data": [
            {"value": [days.index(r.ngay), order[::-1].index(r.category_name), round(r.discounted_share_pct, 1)],
             "name": f"{r.category_name} · {r.ngay}: {ui.pct(r.discounted_share_pct, 1)} đang giảm giá"}
            for r in hm.itertuples()],
            "itemStyle": {"borderColor": ui.T("card"), "borderWidth": 2, "borderRadius": 3}}],
    }, height=120 + 24 * len(order), alt=f"Tỉ lệ khuyến mãi theo ngày và nhóm hàng của {site}")

# ---------------------------------------------------------------- 05 danh mục
ui.section("Danh mục sản phẩm", "cơ cấu và sản phẩm mới", 5)
left, right = st.columns([2, 3], gap="medium")
with left:
    with ui.card(height="stretch"):
        mm = mine.sort_values("product_count")
        ui.card_title(f"{big_cat.category_name} chiếm {ui.pct(100 * big_cat.product_count / n_prod, 0)} số sản phẩm",
                      "Số sản phẩm theo nhóm hàng")
        ui.chart({
            "grid": {"left": 8, "right": 44, "top": 4, "bottom": 4, "containLabel": True},
            "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
            "xAxis": {"type": "value", "show": False},
            "yAxis": {"type": "category", "data": mm["category_name"].tolist(), "axisTick": {"show": False},
                      "axisLine": {"show": False}},
            "series": [{"type": "bar", "data": mm["product_count"].tolist(), "barWidth": 12,
                        "itemStyle": {"color": color, "borderRadius": 4},
                        "label": {"show": True, "position": "right", "color": ui.T("muted")}}],
        }, height=max(300, 24 * len(mm) + 20), alt=f"Số sản phẩm theo nhóm hàng của {site}")
with right:
    with ui.card(height="stretch"):
        first_day = q("select min(snapshot_date) as d from marts.fct_price_daily where site = ?", code)["d"].iloc[0]
        new = q("""select p.product_name, p.product_url, p.first_seen_date, c.category_name as meta, i.image_url,
                          f.price_vnd, f.list_price_vnd, f.discount_pct
                   from marts.dim_product p join marts.dim_category c using (category_group)
                   join marts.fct_price_daily f on f.product_key = p.product_key and f.snapshot_date = p.last_seen_date
                   left join marts.dim_product_image i on i.product_key = p.product_key
                   where p.site = ? and p.is_active and p.first_seen_date > ?
                     and p.first_seen_date >= (select max(snapshot_date) - 6 from marts.fct_price_daily where site = ?)
                   order by p.first_seen_date desc, i.image_url is null, f.discount_pct desc""", code, first_day, code)
        new["site_name"] = site
        ui.card_title(f"{ui.num(len(new))} sản phẩm mới xuất hiện trong 7 ngày gần nhất",
                      "Sản phẩm lần đầu thấy trên website (không tính ngày đầu tiên theo dõi) và vẫn còn bán")
        ui.product_cards(new, limit=6, show_site=False)

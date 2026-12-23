"""Tổng quan hàng hóa: các tín hiệu ngoài giá tại ngày chọn ở lịch – hết hàng, sản phẩm mới / ngừng bán, lượt xem –
và website nào có tín hiệu nào (bảng 8 web), dẫn tới 3 trang chi tiết."""

import datetime as dt

import pandas as pd
import streamlit as st

import ui
from auth import can_view
from data import q
from sections.hh_common import ref_date

ui.page_header("Tổng quan hàng hóa", eyebrow="Phân tích hàng hóa")
d = ref_date("fct_price_daily")
if d is None:
    st.stop()
d7 = d - dt.timedelta(days=6)

size = q("""select site, count(*) as n from (
              select site, product_key from marts.fct_price_daily where snapshot_date = ?
              union all select site, product_key from marts.mart_fnb_menu where snapshot_date = ?) x group by 1""", d, d)
# tỉ lệ đứt hàng = hết tạm thời / hàng cửa hàng có kinh doanh (bỏ hết kéo dài) – xem sections/het_hang.py
stock = q("""select site, snapshot_date, count(*) filter (where oos_type = 'tam_thoi') as oos,
                    count(*) filter (where oos_type is distinct from 'keo_dai') as n,
                    count(*) filter (where oos_type = 'tam_thoi')::double
                      / nullif(count(*) filter (where oos_type is distinct from 'keo_dai'), 0) as pct,
                    count(*) filter (where stock_change = 'vua_het') as new_oos
             from marts.mart_stock_status where snapshot_date <= ? group by 1, 2""", d)
chg = q("""select site, count(*) filter (where change_type = 'moi') as moi,
                  count(*) filter (where change_type = 'ngung') as ngung
           from marts.mart_assortment_change where change_date between ? and ? group by 1""", d7, d)
views = q("""select snapshot_date, sum(views_per_day) as v from marts.mart_product_interest
             where snapshot_date <= ? and views_per_day is not null group by 1 order by 1""", d)
names = q("select site, site_name, price_area from marts.dim_site")
n_alt = int(q("""select count(distinct product_key) as n from marts.mart_stock_alternatives
                 where snapshot_date = ?""", d)["n"].iloc[0])

stock["snapshot_date"] = pd.to_datetime(stock["snapshot_date"]).dt.date
st_now = stock[stock["snapshot_date"] == d]
st_prev = stock[stock["snapshot_date"] < d].sort_values("snapshot_date").groupby("site").tail(1)
pct_now = st_now["oos"].sum() / st_now["n"].sum() if len(st_now) else None
pct_prev = st_prev["oos"].sum() / st_prev["n"].sum() if len(st_prev) else None
v_now = views[pd.to_datetime(views["snapshot_date"]).dt.date == d]["v"].sum() if len(views) else None

ui.kpi_tiles([
    dict(label="Tỉ lệ đứt hàng", value=ui.pct(100 * pct_now, 1) if pct_now is not None else "–",
         sub=(f"Co.op, Kingfood, Lotte · {ui.change(100 * (pct_now - pct_prev), 1, ' điểm %')}"
              if pct_now is not None and pct_prev is not None else "Co.op, Kingfood, Lotte"),
         spark=(stock.groupby("snapshot_date")[["oos", "n"]].sum().pipe(lambda x: x["oos"] / x["n"]).tolist()
                if len(stock) else None)),
    dict(label="Mới hết hàng", value=ui.num(st_now["new_oos"].sum()),
         sub=f"{ui.num(n_alt)} sản phẩm hết hàng có nguồn thay thế"),
    dict(label="Mới lên kệ / ngừng bán", value=f"{ui.num(chg['moi'].sum())} / {ui.num(chg['ngung'].sum())}",
         sub=f"{d7:%d/%m}–{d:%d/%m}"),
    dict(label="Lượt xem Lotte Mart", value=ui.num(v_now) if v_now else "–", sub="lượt/ngày",
         spark=views["v"].tolist() if len(views) else None, color=ui.site_color("Lotte Mart")),
])

# ---------------------------------------------------------------- bảng tín hiệu theo website
with ui.card():
    ui.card_title(f"Tín hiệu phi giá theo website · {d:%d/%m/%Y}", "– : không công bố hoặc chưa đủ tin cậy")
    t = names.merge(size, on="site", how="left").merge(st_now[["site", "pct", "new_oos"]], on="site", how="left") \
             .merge(chg, on="site", how="left")
    t["views"] = t["site"].map({"lottemart": v_now})
    t["note"] = t["site"].map({
        "bachhoaxanh": "Không có nhãn tồn kho; ẩn hàng hết → không tính ngừng bán",
        "sieuthigo": "Không có nhãn tồn kho; danh mục từ 12/12, ngừng bán khi vắng ≥ 7 ngày",
        "kingfoodmart": "Danh mục không đầy đủ mỗi ngày → loại khỏi biến động danh mục",
        "lottemart": "Nhãn tồn kho từ 16/12; duy nhất có lượt xem",
        "cooponline": "Tồn kho theo một cửa hàng cố định"}).fillna("F&B: biến động thực đơn")
    t.loc[t["site"] == "kingfoodmart", ["moi", "ngung"]] = None
    nums = ["n", "pct", "new_oos", "moi", "ngung", "views"]
    t[nums] = t[nums].apply(pd.to_numeric, errors="coerce")     # None -> NaN: ô trống thay vì chữ "None"
    t["pct"] = 100 * t["pct"]
    t["order"] = t["site_name"].map({s: i for i, s in enumerate(ui.SITES)})
    t = t.sort_values("order")
    show = t[["site_name", "price_area", "note"]].copy()
    for c in ["n", "new_oos", "moi", "ngung", "views"]:
        show[c] = t[c].map(lambda v: "–" if pd.isna(v) else ui.num(v))
    show["pct"] = t["pct"].map(lambda v: "–" if pd.isna(v) else ui.pct(v, 1))
    st.dataframe(show[["site_name", "price_area", "n", "pct", "new_oos", "moi", "ngung", "views", "note"]], hide_index=True,
                 width="stretch", height=35 * (len(show) + 1) + 3, alt="Tín hiệu hàng hóa theo website",
                 column_config={
                     "site_name": "Website", "price_area": st.column_config.TextColumn("Bối cảnh giá", width="medium"), "n": "Sản phẩm", "pct": "Đứt hàng", "new_oos": "Mới hết hàng",
                     "moi": "Mới (7 ngày)", "ngung": "Ngừng bán (7 ngày)", "views": "Lượt xem/ngày",
                     "note": st.column_config.TextColumn("Ghi chú", width="large")})

# ---------------------------------------------------------------- dẫn tới trang chi tiết
st.html("""<style>
[class*='st-key-lc_hh_']{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:18px 20px}
[class*='st-key-lc_hh_']:hover{box-shadow:0 14px 30px rgba(60,30,15,.14)}
.ds-lc b{font-size:16px;color:var(--ink)} .ds-lc p{margin:6px 0 10px;color:var(--muted);font-size:13.5px}
.ds-lc .go{color:var(--accent);font-weight:600;font-size:13.5px}
</style>""")
role = st.session_state.get("auth", {}).get("role", "")
cards = [
    ("het_hang", ":material/remove_shopping_cart:", "Tình trạng hết hàng",
     "Tỉ lệ đứt hàng, chuyển trạng thái tồn kho, nguồn cung thay thế."),
    ("chung_loai", ":material/swap_vert:", "Sản phẩm mới & ngừng bán",
     "Sản phẩm mới và ngừng bán theo website, ngày, nhóm hàng."),
    ("quan_tam", ":material/visibility:", "Mức độ quan tâm",
     "Lượt xem/ngày (Lotte Mart) theo sản phẩm, nhóm hàng, mức giảm giá."),
]
for col, (key, _icon, title, desc) in zip(st.columns(3, gap="medium"), cards):
    with col:
        ok = can_view(role, key)
        ui.link_card(f"hh_{key}", f"<div class='ds-lc'><b>{ui.esc(title)}</b><p>{ui.esc(desc)}</p>"
                                  f"{'<span class=go>Xem chi tiết →</span>' if ok else ''}</div>",
                     f"app_pages/{key}.py" if ok else None)

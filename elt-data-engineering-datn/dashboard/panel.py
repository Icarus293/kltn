"""Khung bên phải (cố định ở mép phải mọi trang, thu gọn được thành dải hẹp):

  - ô tìm sản phẩm toàn hệ thống (mở hộp thoại kết quả: giá ở mọi website tại lần thu thập gần nhất);
  - thẻ ngày lớn (ngày dữ liệu đang xem) – phong cách "lịch tối giản" có vệt màu mờ;
  - lịch dữ liệu: ngày có lần thu thập bấm được (= chọn ngày ở bộ lọc chung), ngày khác mờ;
  - tình trạng thu thập của 8 website (ngày mới nhất của từng web).
Trạng thái mở / thu gọn giữ trong session_state["rp_open"].
"""

import calendar
import html

import pandas as pd
import streamlit as st

import ui
from data import LATEST, q, snapshot_dates

WEEKDAY = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]

_CSS = """<style>
/* chừa chỗ cho khung phải */
.stApp:has(.st-key-rpanel) [data-testid="stMain"]{padding-right:316px}
.stApp:has(.st-key-rpanel_min) [data-testid="stMain"]{padding-right:64px}
/* nằm sát mép trên (menu ⋮ của Streamlit đã ẩn, chức năng chuyển vào Cài đặt ở thanh bên) */
.st-key-rpanel,.st-key-rpanel_min{position:fixed!important;top:10px;right:0;height:calc(100vh - 10px);z-index:99;
  background:var(--sbg);border-left:1px solid var(--line);overflow-y:auto;overflow-x:hidden}
.st-key-rpanel{width:316px;padding:14px 20px 24px;gap:14px;border-top-left-radius:18px;border-top:1px solid var(--line)}
.st-key-rpanel_min{width:64px;padding:14px 10px 16px;align-items:center;gap:10px;border-top-left-radius:18px;border-top:1px solid var(--line)}
.st-key-rpanel_min .vt{writing-mode:vertical-rl;transform:rotate(180deg);font-size:13px;font-weight:600;
  color:var(--muted);letter-spacing:.06em;margin-top:6px}
.st-key-rp_head{align-items:center}
.rp-t{font-size:15px;font-weight:700;color:var(--ink);margin:0}
.rp-s{font-size:12px;color:var(--subtle);margin:2px 0 0;line-height:1.4}
/* thẻ ngày lớn */
.rp-day{position:relative;overflow:hidden;border-radius:22px;background:var(--card);border:1px solid var(--line);
  padding:18px 20px 16px;min-height:178px}
.rp-day .blob{position:absolute;width:120px;height:120px;right:-34px;bottom:-40px;border-radius:50%;
  background:radial-gradient(circle at 40% 40%,#F07A14,#D82231 70%);filter:blur(1px);opacity:.9}
.rp-day .blob2{position:absolute;width:130px;height:130px;right:40px;bottom:-60px;border-radius:50%;
  background:radial-gradient(circle,rgba(240,122,20,.45),transparent 70%);filter:blur(18px)}
.rp-day .wd{position:relative;font-size:30px;font-weight:600;color:var(--ink);line-height:1.05;letter-spacing:-.02em}
.rp-day .dn{position:relative;font-size:46px;font-weight:300;color:var(--faint);line-height:1;letter-spacing:-.03em}
.rp-day .sb{position:relative;z-index:2;font-size:12.5px;color:var(--muted);margin-top:12px;line-height:1.5;max-width:56%}
.rp-day .tag{position:absolute;top:16px;right:16px;font-size:11px;font-weight:700;letter-spacing:.08em;color:var(--accent);
  text-align:right;line-height:1.4}
/* lịch */
.cal-t{font-size:13.5px;font-weight:700;color:var(--ink);text-align:center;margin:0}
.st-key-cal{display:grid!important;grid-template-columns:repeat(7,1fr);gap:4px!important}
.st-key-cal>div{width:auto!important;min-width:0}
.cal-wd{display:block;text-align:center;font-size:11px;font-weight:700;color:var(--subtle);padding:2px 0}
.st-key-cal button{width:100%;min-height:32px!important;height:32px;padding:0!important;border-radius:50%!important;font-size:12.5px}
.st-key-cal button p{font-size:12.5px!important;font-variant-numeric:tabular-nums}
.st-key-cal button:disabled{background:transparent!important;border-color:transparent!important;opacity:.4}
.st-key-cal button:not(:disabled):not([kind="primary"]){border-color:transparent;background:var(--card);
  box-shadow:inset 0 -2px 0 rgba(216,34,49,.4)}
.st-key-cal_nav{align-items:center}
.st-key-cal_nav button,.st-key-rp_head button,.st-key-rpanel_min button{border-radius:50%!important;min-height:34px;
  width:34px;padding:0!important}
.rp-lg{font-size:12px;color:var(--subtle);margin:0}
/* tình trạng website */
.rp-sites{display:flex;flex-direction:column;gap:2px;background:var(--card);border:1px solid var(--line);border-radius:16px;
  padding:8px 12px}
.rp-sites div{display:flex;align-items:center;gap:9px;font-size:13px;color:var(--text);padding:4px 0}
.rp-sites img{width:22px;height:22px;border-radius:6px}
.rp-sites span{margin-left:auto;font-size:12px;color:var(--subtle);font-variant-numeric:tabular-nums}
.rp-sites i{width:7px;height:7px;border-radius:50%;flex:none}
@media (max-width:1280px){.stApp:has(.st-key-rpanel) [data-testid="stMain"]{padding-right:64px}
  .st-key-rpanel{box-shadow:-12px 0 32px rgba(0,0,0,.15)}}
</style>"""


def _pick(d) -> None:
    st.session_state["g_date"] = d


def _shift(step: int) -> None:
    y, m = st.session_state["cal_ym"]
    m += step
    st.session_state["cal_ym"] = (y + (m - 1) // 12, (m - 1) % 12 + 1)


def _toggle() -> None:
    st.session_state["rp_open"] = not st.session_state.get("rp_open", True)


@st.dialog("Tìm sản phẩm", width="large")
def search_dialog() -> None:
    term = st.text_input("Tên sản phẩm", key="rp_q2", placeholder="Ví dụ: sữa tươi, nước mắm, pizza… (gõ không dấu "
                         "cũng được)")
    term = (term or "").strip()
    if len(term) < 2:
        st.caption("Nhập ít nhất 2 ký tự.")
        return
    like = f"%{term.lower()}%"
    res = q("""
        with ls as (select site, max(snapshot_date) as d from marts.fct_price_daily group by 1),
             lf as (select site, max(snapshot_date) as d from marts.mart_fnb_menu group by 1)
        select * from (
          select p.product_name, s.site_name, f.price_vnd, f.list_price_vnd, f.discount_pct, i.image_url, p.product_url
          from marts.fct_price_daily f join ls on f.site = ls.site and f.snapshot_date = ls.d
          join marts.dim_product p using (product_key) join marts.dim_site s on s.site = f.site
          left join marts.dim_product_image i using (product_key)
          where strip_accents(lower(p.product_name)) like strip_accents(?)
          union all
          select m.product_name, s.site_name, m.price_vnd, m.list_price_vnd, m.discount_pct, i.image_url, m.product_url
          from marts.mart_fnb_menu m join lf on m.site = lf.site and m.snapshot_date = lf.d
          join marts.dim_site s on s.site = m.site left join marts.dim_product_image i using (product_key)
          where strip_accents(lower(m.product_name)) like strip_accents(?))
        order by price_vnd limit 300""", like, like)
    if res.empty:
        st.info("Không tìm thấy sản phẩm phù hợp tại lần thu thập gần nhất.", icon=":material/search_off:")
        return
    by_site = res.groupby("site_name").size().sort_values(ascending=False)
    st.caption(f"{ui.num(len(res))} kết quả (tối đa 300, sắp theo giá tăng dần) · "
               + " · ".join(f"{s}: {n}" for s, n in by_site.items()))
    sites = st.pills("Lọc theo website", by_site.index.tolist(), selection_mode="multi", key="rp_sites",
                     label_visibility="collapsed")
    if sites:
        res = res[res["site_name"].isin(sites)]
    ui.product_cards(res, limit=60)


def right_panel() -> None:
    st.html(_CSS)
    days = snapshot_dates()
    cur = st.session_state.get("g_date", LATEST)
    if not st.session_state.get("rp_open", True):
        with st.container(key="rpanel_min"):
            st.button(":material/calendar_month:", key="rp_open_btn", on_click=_toggle, help="Mở lịch dữ liệu")
            ref = cur if cur != LATEST else (days[0] if days else None)
            if ref:
                st.html(f"<div class='vt'>{'Mới nhất' if cur == LATEST else 'Đang xem'} · {ref:%d/%m/%Y}</div>")
        return

    with st.container(key="rpanel"):
        with st.container(horizontal=True, key="rp_head", wrap=False, vertical_alignment="center"):
            st.html("<p class='rp-t'>Lịch dữ liệu</p><p class='rp-s'>Chọn ngày để xem lại số liệu của trang này</p>",
                    width="stretch")
            st.button(":material/keyboard_double_arrow_right:", key="rp_close", on_click=_toggle, help="Thu gọn khung")
        if not days:
            return
        ref = cur if cur != LATEST else days[0]
        n_rows = q("select count(*) as n from marts.fct_price_daily where snapshot_date = ?", ref)["n"].iloc[0]
        st.html(f"""<div class='rp-day'><div class='blob2'></div><div class='blob'></div>
          <div class='tag'>{'MỚI NHẤT' if cur == LATEST else 'ĐANG XEM'}</div>
          <div class='wd'>{WEEKDAY[ref.weekday()]}</div><div class='dn'>{ref:%d.%m}</div>
          <div class='sb'>{ui.num(n_rows)} giá siêu thị ghi nhận ngày {ref:%d/%m/%Y}</div></div>""")

        have = set(days)
        st.session_state.setdefault("cal_ym", (ref.year, ref.month))
        y, m = st.session_state["cal_ym"]
        with st.container(horizontal=True, key="cal_nav", wrap=False, vertical_alignment="center"):
            st.button(":material/chevron_left:", key="cal_prev", on_click=_shift, args=(-1,),
                      disabled=(y, m) <= (min(days).year, min(days).month), help="Tháng trước")
            st.html(f"<p class='cal-t'>Tháng {m:02d}/{y}</p>", width="stretch")
            st.button(":material/chevron_right:", key="cal_next", on_click=_shift, args=(1,),
                      disabled=(y, m) >= (max(days).year, max(days).month), help="Tháng sau")
        with st.container(key="cal"):
            for wd in ("T2", "T3", "T4", "T5", "T6", "T7", "CN"):
                st.html(f"<span class='cal-wd'>{wd}</span>")
            for week in calendar.Calendar(0).monthdatescalendar(y, m):
                for d in week:
                    if d.month != m:
                        st.html("<span class='cal-wd'>&nbsp;</span>")
                        continue
                    st.button(str(d.day), key=f"cal_{d:%Y%m%d}", disabled=d not in have, on_click=_pick, args=(d,),
                              type="primary" if d == cur else "secondary",
                              help=f"Xem dữ liệu ngày {d:%d/%m/%Y}" if d in have else None)
        with st.container(horizontal=True, vertical_alignment="center", wrap=False):
            st.html(f"<p class='rp-lg'>{len(days)} ngày có dữ liệu · bấm ngày để chọn</p>", width="stretch")
            st.button("Mới nhất", key="cal_latest", on_click=_pick, args=(LATEST,), disabled=cur == LATEST)

        last = q("""select site, max(d) as d from (select site, snapshot_date as d from marts.fct_price_daily
                    union all select site, snapshot_date from marts.mart_fnb_menu) group by 1""").set_index("site")["d"]
        top = pd.Timestamp(last.max())
        rows = []
        for s in ui.SITES:
            d = last.get(ui.SITE_CODE[s])
            if d is None:
                continue
            ok = pd.Timestamp(d) == top
            rows.append(f"<div><img src='{ui.logo_url(s)}' alt=''>{html.escape(s)}<span>{pd.Timestamp(d):%d/%m}</span>"
                        f"<i style='background:{'#2E9E5B' if ok else '#D97706'}' "
                        f"title='{'Đã thu thập ngày mới nhất' if ok else 'Chưa có dữ liệu ngày mới nhất'}'></i></div>")
        st.html("<p class='rp-t' style='margin-top:4px'>Tình trạng thu thập</p><div class='rp-sites'>" + "".join(rows) + "</div>")

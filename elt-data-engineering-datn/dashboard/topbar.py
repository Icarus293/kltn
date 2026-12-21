"""Thanh trên cùng (dính khi cuộn) và chân thanh bên.

Thanh trên: cụm canh phải gồm ô tìm sản phẩm (mở hộp thoại tìm ở 8 website), chuông thông báo dữ liệu (website chưa có
dữ liệu ngày mới nhất, lượt cào lỗi, thời điểm cập nhật; có số đếm) và thẻ tài khoản (avatar + tên + vai trò; mở ra:
chức danh, đăng xuất).
Chân thanh bên: hai dòng kiểu menu "Mẹo sử dụng" và "Cài đặt" (mở popover).
"""

import html

import pandas as pd
import streamlit as st

import ui
from auth import ROLES
from data import q

_CSS_SIDE = """<style>
/* thanh bên cố định độ rộng: tắt tay kéo đổi kích thước (vẫn thu gọn / mở được bằng nút) */
[data-testid="stSidebarResizeHandle"],[data-testid="stSidebar"] div[style*="col-resize"]{display:none!important}
.stApp:not(:has([data-testid="stExpandSidebarButton"])) section[data-testid="stSidebar"]{width:262px!important;
  min-width:262px!important;max-width:262px!important}
.stApp [data-testid="stMainBlockContainer"]{padding-top:.9rem!important}
[data-testid="stAppDeployButton"]{display:none!important}
/* menu ⋮ của Streamlit: ẩn (vẫn còn trong trang để script bấm hộ) – giao diện / in trang nằm trong Cài đặt */
[data-testid="stMainMenu"]{opacity:0!important;pointer-events:none!important;width:0!important;overflow:hidden}
[data-testid="stMainMenuPopover"]{opacity:0!important}
.st-key-sb_rerun{display:none!important}
/* hộp Cài đặt: gọn (300px), các dòng kiểu menu */
[data-testid="stPopoverBody"]:has(.st-key-setbox){width:300px!important;min-width:0!important;max-width:300px!important;
  padding:14px 14px 10px!important}
.st-key-setbox{gap:6px!important}
.set-h{font-size:11px;font-weight:700;letter-spacing:.1em;text-transform:uppercase;color:var(--subtle);margin:6px 2px 0}
.set-n{font-size:12px;color:var(--subtle);margin:2px 2px 0;line-height:1.45}
.st-key-set_theme{gap:4px!important;background:var(--line2);border-radius:10px;padding:3px}
.st-key-set_theme button{min-height:32px;padding:0 6px!important;border-radius:8px!important;border:none!important;
  background:transparent!important}
.st-key-set_theme button[kind="primary"]{background:var(--card)!important;box-shadow:0 1px 4px rgba(0,0,0,.12)}
.st-key-set_theme button[kind="primary"] p{color:var(--ink)!important}
.st-key-set_theme button p{font-size:13px!important}
[class*="st-key-set_rows"] button{justify-content:flex-start;min-height:36px;border:none!important;
  background:transparent!important;padding:0 8px!important;border-radius:8px!important}
[class*="st-key-set_rows"] button:hover,[class*="st-key-set_rows"] [data-testid="stPageLink"] a:hover{background:var(--line2)!important}
[class*="st-key-set_rows"] button p,[class*="st-key-set_rows"] [data-testid="stPageLink"] p{font-size:13.5px!important}
[class*="st-key-set_rows"]{gap:0!important}
[class*="st-key-set_rows"] button>div{justify-content:flex-start!important;width:100%}
[class*="st-key-set_rows"] [data-testid="stIconMaterial"]{color:var(--muted)!important}
.st-key-set_theme button[kind="primary"] [data-testid="stIconMaterial"]{color:var(--ink)!important}
[class*="st-key-set_rows"] [data-testid="stCheckbox"]{padding:4px 8px}
[class*="st-key-set_rows"] [data-testid="stPageLink"] a{padding:6px 8px;border-radius:8px}
[class*="st-key-set_rows"] [data-testid="stCheckbox"] p{font-size:13.5px!important}
[data-testid="stHeader"]{background:transparent!important;pointer-events:none}
[data-testid="stHeader"] *{pointer-events:none}
[data-testid="stHeader"] button,[data-testid="stHeader"] a,[data-testid="stHeader"] img{pointer-events:auto}
.stApp:has([data-testid="stExpandSidebarButton"]) [data-testid="stHeader"]{z-index:1000002!important}
/* chân thanh bên: 2 dòng kiểu menu */
[data-testid="stSidebarContent"]{scrollbar-width:none}
[data-testid="stSidebarContent"]::-webkit-scrollbar{display:none}
.st-key-sb_foot{gap:2px!important}
.stApp:not(:has([data-testid="stExpandSidebarButton"])) [data-testid="stSidebarNav"]{padding-left:10px;padding-right:10px}
.stApp:not(:has([data-testid="stExpandSidebarButton"])) [data-testid="stSidebarUserContent"]{padding-left:12px;padding-right:12px}
.st-key-sb_foot [data-testid="stPopover"]>div>button,.st-key-sb_foot [data-testid="stPopover"] button{
  width:100%;justify-content:flex-start;border:none!important;background:transparent!important;min-height:42px;
  border-radius:10px!important;padding:0 10px!important}
.st-key-sb_foot [data-testid="stPopover"] button:hover{background:var(--line2)!important}
.st-key-sb_foot [data-testid="stPopover"] button p{font-size:15px!important;color:var(--text)!important}
.st-key-sb_foot [data-testid="stPopover"] button [data-testid="stIconMaterial"]{font-size:20px!important;color:var(--muted)!important}
.sb-tip{display:flex;gap:10px;padding:8px 0;border-bottom:1px solid var(--line2);font-size:14px;color:var(--text);line-height:1.5}
.sb-tip:last-child{border-bottom:none}
.sb-tip b{display:block;color:var(--ink)}
.sb-tip span.n{width:24px;height:24px;border-radius:50%;background:var(--line2);color:var(--accent);font-weight:700;
  font-size:12.5px;display:flex;align-items:center;justify-content:center;flex:none;margin-top:1px}
/* thanh bên thu gọn: logo + nút mở nằm giữa dải icon */
.stApp:has([data-testid="stExpandSidebarButton"]) [data-testid="stHeader"]{z-index:1000002!important}
/* thu gọn: ẩn logo ở đầu trang, dùng logo có sẵn ở đầu thanh bên (đi cùng dải icon nên không lệch), nút » đặt cạnh */
.stApp:has([data-testid="stExpandSidebarButton"]) [data-testid="stHeaderLogoContainer"]{display:none!important}
.stApp:has([data-testid="stExpandSidebarButton"]) [data-testid="stSidebarHeader"]{display:flex!important;position:absolute;
  top:0;left:0;width:92px;height:64px;padding:16px 0 0 0!important;margin:0!important;z-index:5;justify-content:center}
.stApp:has([data-testid="stExpandSidebarButton"]) [data-testid="stSidebarLogo"]{position:fixed!important;left:31px!important;
  top:23px!important;width:30px!important;height:auto!important;max-height:36px}   /* tâm x=46 = tâm cột icon */
.stApp:has([data-testid="stExpandSidebarButton"]) [data-testid="stExpandSidebarButton"]{position:fixed!important;left:66px!important;
  top:32px!important;z-index:1000001}
.stApp:has([data-testid="stExpandSidebarButton"]) [data-testid="stSidebarNav"]{padding-top:76px!important}
.stApp:has([data-testid="stExpandSidebarButton"]) [data-testid="stSidebarNavItems"]{padding:0!important}
.stApp:has([data-testid="stExpandSidebarButton"]) [data-testid="stSidebarNavLink"]{width:48px!important;min-height:46px;
  margin:3px auto!important;padding:0!important}
</style>"""


_CSS = """<style>
/* thanh trên: chỉ cụm bên phải, không nền */
/* Streamlit bọc thanh trong stLayoutWrapper chỉ cao bằng thanh -> phải cho khung bọc bám dính */
[data-testid="stLayoutWrapper"]:has(> .st-key-topbar){position:sticky;top:0;z-index:60;margin-top:-.9rem;
  padding:.6rem 0 .6rem;background:color-mix(in srgb,var(--canvas) 85%,transparent);
  backdrop-filter:blur(14px) saturate(1.2);-webkit-backdrop-filter:blur(14px) saturate(1.2);
  border-bottom:1px solid color-mix(in srgb,var(--line) 60%,transparent)}
.st-key-tb_rerun{display:none!important}
.st-key-topbar{flex-wrap:nowrap!important;justify-content:flex-end!important;align-items:center;gap:10px!important;
  padding-right:0}
.st-key-tb_theme button{width:44px;min-height:44px;height:44px;border-radius:50%!important;padding:0!important;
  justify-content:center;background:var(--card)!important;border:1px solid var(--line)!important;
  box-shadow:0 6px 18px rgba(60,30,15,.07)}
.st-key-tb_theme button [data-testid="stIconMaterial"]{font-size:21px!important;color:var(--text)!important}
/* ô tìm: kéo dài từ mép trái khung nội dung tới sát chuông (chiếm hết chỗ trống của thanh) */
/* (Streamlit bọc container có key trong stLayoutWrapper xếp dọc -> co giãn đặt ở phần tử con trực tiếp của thanh) */
.st-key-topbar>[data-testid="stLayoutWrapper"]:has(.st-key-tb_search),.st-key-topbar>.st-key-tb_search{
  flex:1 1 auto!important;min-width:220px;width:auto!important;height:auto!important;margin-right:6px!important}
/* ô tìm canh mép trái khung nội dung, cụm chuông / giao diện / tài khoản canh mép phải; chữ trong ô canh trái */
.st-key-tb_search button>div{justify-content:flex-start!important;width:100%}
.st-key-tb_search button p{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.st-key-tb_search{width:100%!important;flex:none!important}
.st-key-tb_search [data-testid="stElementContainer"],.st-key-tb_search .stButton{width:100%!important}
.st-key-tb_search button{width:100%;min-height:44px;border-radius:999px!important;justify-content:flex-start;
  padding:0 18px!important;background:var(--card)!important;border:1px solid var(--line)!important;
  box-shadow:0 6px 18px rgba(60,30,15,.07);transition:border-color .2s,box-shadow .2s}
.st-key-tb_search button:hover{border-color:var(--faint)!important;box-shadow:0 8px 22px rgba(60,30,15,.12)}
.st-key-tb_search button p{font-size:14px!important;color:var(--subtle)!important;font-weight:400}
.st-key-tb_search button [data-testid="stIconMaterial"]{color:var(--subtle)!important;font-size:20px!important}
[class*='st-key-tb_bell'] button{width:44px;min-height:44px;height:44px;border-radius:50%!important;padding:0!important;
  justify-content:center;background:var(--card)!important;border:1px solid var(--line)!important;
  box-shadow:0 6px 18px rgba(60,30,15,.07)}
[class*='st-key-tb_bell'] button [data-testid="stIconMaterial"]{font-size:21px!important;color:var(--text)!important}
[class*='st-key-tb_bell'] button p{position:absolute;top:-4px;right:-4px;min-width:19px;height:19px;border-radius:999px;
  background:var(--accent);color:#fff!important;font-size:11px!important;font-weight:700;display:flex;align-items:center;
  justify-content:center;padding:0 5px}
.st-key-tb_bell0 button p{display:none!important}
[class*='st-key-tb_bell'] button div[aria-hidden="true"]{display:none}  /* mũi tên của popover, giữ icon chuông */
.st-key-tb_user button{min-height:44px;border-radius:999px!important;padding:4px 16px 4px 4px!important;
  background:var(--card)!important;border:1px solid var(--line)!important;box-shadow:0 6px 18px rgba(60,30,15,.07);gap:10px}
.st-key-tb_user button p{font-size:14px!important;font-weight:600;color:var(--ink)!important;line-height:1.15;text-align:left}
.tb-note{display:flex;gap:10px;padding:9px 0;border-bottom:1px solid var(--line2);font-size:14px;color:var(--text);line-height:1.5}
.tb-note:last-child{border-bottom:none}
.tb-note i{width:9px;height:9px;border-radius:50%;flex:none;margin-top:7px}
.tb-acc{display:flex;gap:12px;align-items:center;margin-bottom:8px}
.tb-acc .av{width:48px;height:48px;border-radius:50%;background:var(--accent);color:#fff;font-weight:700;display:flex;
  align-items:center;justify-content:center;font-size:16px;flex:none}
.tb-acc b{font-size:15.5px;color:var(--ink)}.tb-acc small{display:block;font-size:13px;color:var(--subtle)}
</style>"""


def _menu(item: str) -> None:
    """Hẹn bấm một mục của menu ⋮ (đã ẩn) ở lượt chạy này: "theme-Light" / "theme-Dark" / "theme-System" / "print"."""
    st.session_state["_menu_act"] = item


def _run_menu_action() -> None:
    """Thực hiện mục đã hẹn: mở menu ⋮ ẩn -> bấm mục -> đóng menu; đổi giao diện thì bấm nút ẩn sb_rerun để trang chạy
    lại (bộ màu biểu đồ ui.mode() theo giao diện mới). Nonce để script chạy lại mỗi lần."""
    import time

    item = st.session_state.pop("_menu_act", None)
    if not item:
        return
    rerun = "true" if item.startswith("theme") else "false"
    st.html(f"""<div class='ds-js' data-n='{time.time()}'><script>(async () => {{
      const w = ms => new Promise(r => setTimeout(r, ms));
      const b = document.querySelector('[data-testid="stMainMenuButton"]'); if (!b) return;
      b.click(); await w(250);
      const it = document.querySelector('[data-testid="stMainMenuItem-{item}"]'); if (it) it.click();
      await w(200);
      document.dispatchEvent(new KeyboardEvent('keydown', {{key: 'Escape', bubbles: true}}));
      if ({rerun}) {{ await w(250); const r = document.querySelector('.st-key-sb_rerun button'); if (r) r.click(); }}
    }})();</script></div>""", unsafe_allow_javascript=True)


def _logout() -> None:
    for k in ("auth", "login_fail"):
        st.session_state.pop(k, None)


def _notes() -> list[tuple[str, str]]:
    """(màu, nội dung) – các điểm cần chú ý về dữ liệu ở lần thu thập gần nhất."""
    out = []
    last = q("""select s.site_name, max(d) as d from (select site, snapshot_date as d from marts.fct_price_daily
                union all select site, snapshot_date from marts.mart_fnb_menu) x join marts.dim_site s using (site)
                group by 1""")
    top = pd.Timestamp(last["d"].max())
    lag = last[pd.to_datetime(last["d"]) < top]
    for r in lag.itertuples():
        out.append((ui.STATUS["warn"], f"<b>{html.escape(r.site_name)}</b> chưa có dữ liệu ngày {top:%d/%m} "
                                       f"(gần nhất {pd.Timestamp(r.d):%d/%m})."))
    bad = q("""select site_name, failed_count, skipped_count from marts.mart_crawl_quality t
               where snapshot_date = (select max(snapshot_date) from marts.mart_crawl_quality)
                 and failed_count + skipped_count > 0""")
    for r in bad.itertuples():
        out.append((ui.STATUS["error"], f"<b>{html.escape(r.site_name)}</b>: {int(r.failed_count)} danh mục lỗi, "
                                        f"{int(r.skipped_count)} danh mục bỏ qua ở lần thu thập gần nhất."))
    n = q("select count(*) as n from marts.fct_price_daily where snapshot_date = ?", top.date())["n"].iloc[0]
    out.append((ui.STATUS["ok"], f"Dữ liệu cập nhật lúc <b>{ui.updated_at():%H:%M %d/%m/%Y}</b> · "
                                 f"{ui.num(n)} giá siêu thị ngày {top:%d/%m}."))
    return out


def top_bar(auth: dict) -> None:
    from panel import search_dialog

    st.html(_CSS)
    notes = _notes()
    n_warn = sum(1 for c, _ in notes if c != ui.STATUS["ok"])
    user = auth.get("user")
    with st.container(horizontal=True, key="topbar", vertical_alignment="center", horizontal_alignment="right"):
        with st.container(key="tb_search", width="content"):
            if st.button("Tìm sản phẩm ở 8 website…", icon=":material/search:", key="tb_search_btn"):
                search_dialog()
        with st.container(key="tb_bell" if n_warn else "tb_bell0", width="content"):
            with st.popover(str(n_warn) if n_warn else "0", icon=":material/notifications:",
                            help=f"{n_warn} thông báo cần chú ý" if n_warn else "Không có cảnh báo"):
                st.markdown("**Thông báo dữ liệu**")
                st.html("".join(f"<div class='tb-note'><i style='background:{c}'></i><div>{t}</div></div>"
                                for c, t in notes))
        dark = ui.mode() == "dark"
        with st.container(key="tb_theme", width="content"):
            st.button(":material/light_mode:" if dark else ":material/dark_mode:", key="tb_theme_btn",
                      help="Chuyển sang giao diện sáng" if dark else "Chuyển sang giao diện tối",
                      on_click=_menu, args=("theme-Light" if dark else "theme-Dark",))
        with st.container(key="tb_user", width="content"):
            ini = (user or "dev")[:2].upper()
            role_name = ROLES[auth["role"]][0] if user else "Chế độ phát triển"
            # avatar chữ cái đầu vẽ bằng CSS trước nhãn nút (nhãn = tên + vai trò, 2 dòng)
            st.html(f"<style>.st-key-tb_user button:before{{content:'{ini}';width:36px;height:36px;border-radius:50%;"
                    f"background:var(--accent);color:#fff;font-weight:700;font-size:13px;display:flex;align-items:center;"
                    f"justify-content:center;flex:none}}</style>")
            with st.popover(f"{user or 'dev'}  \n:gray[{role_name}]"):
                if user:
                    name, title, desc = ROLES[auth["role"]]
                    st.html(f"<div class='tb-acc'><span class='av'>{html.escape(ini)}</span><div>"
                            f"<b>{html.escape(user)}</b><small>{html.escape(name)}</small></div></div>")
                    st.caption(f"{title} · {desc}")
                    st.button("Đăng xuất", icon=":material/logout:", on_click=_logout, width="stretch",
                              key="tb_logout")
                else:
                    st.caption("Chưa khai báo DASHBOARD_USERS nên không cần đăng nhập.")


def sidebar_footer() -> None:
    """Chân thanh bên: "Mẹo sử dụng" và "Cài đặt" (dòng kiểu menu, mở popover). Kèm CSS chung của thanh bên / đầu trang
    (luôn gọi ở mọi trang, kể cả trang không có thanh trên)."""
    st.html(_CSS_SIDE)
    tips = [("Bấm vào biểu đồ", "Thẻ có nhãn “Bấm để lọc”: bấm cột, lát tròn hay ô màu để lọc danh sách bên dưới; "
             "bấm ✕ trên chip “Đang lọc” để bỏ chọn."),
            ("Chọn ngày ở lịch", "Lịch dữ liệu bên phải đổi ngày cho trang đang xem; nút “Mới nhất” để quay lại."),
            ("Thẻ siêu thị", "Bấm thẻ ở Tổng quan để mở trang phân tích của siêu thị đó."),
            ("Tìm sản phẩm", "Ô tìm ở thanh trên tìm giá ở cả 8 website; gõ không dấu vẫn được."),
            ("Xem số liệu gốc", "Góc mỗi biểu đồ có nút xem bảng số, tải ảnh, phóng to.")]
    with st.container(key="sb_foot"):
        with st.popover("Mẹo sử dụng", icon=":material/lightbulb:", width="stretch"):
            st.markdown("**Mẹo sử dụng**")
            st.html("".join(f"<div class='sb-tip'><span class='n'>{i}</span><div><b>{t}</b>{d}</div></div>"
                            for i, (t, d) in enumerate(tips, 1)))
        with st.popover("Cài đặt", icon=":material/settings:", width="stretch"):
            with st.container(key="setbox"):
                # giao diện: 3 lựa chọn như menu ⋮ cũ (đang dùng = nút nổi)
                st.html("<p class='set-h'>Giao diện</p>")
                dark = ui.mode() == "dark"
                with st.container(horizontal=True, key="set_theme"):
                    for lab, ic, item, on in (("Sáng", ":material/light_mode:", "theme-Light", not dark),
                                              ("Tối", ":material/dark_mode:", "theme-Dark", dark),
                                              ("Hệ thống", ":material/contrast:", "theme-System", False)):
                        st.button(lab, icon=ic, key=f"set_{item}", type="primary" if on else "secondary",
                                  width="stretch", on_click=_menu, args=(item,))
                st.html("<p class='set-h'>Dữ liệu</p>")
                with st.container(key="set_rows"):
                    if st.button("Làm mới dữ liệu", icon=":material/refresh:", width="stretch", key="set_refresh",
                                 help="Xóa bộ nhớ đệm, đọc lại file DuckDB mới nhất"):
                        st.cache_data.clear()
                        st.rerun()
                    st.button("Bỏ mọi bộ lọc", icon=":material/filter_alt_off:", width="stretch", key="set_reset",
                              on_click=ui._reset_filters, help="Ngày về “Mới nhất”, chọn lại đủ 5 siêu thị")
                st.html(f"<p class='set-n'>Dữ liệu cập nhật lúc {ui.updated_at():%H:%M · %d/%m/%Y}</p>"
                        "<p class='set-h'>Hiển thị</p>")
                with st.container(key="set_rows2"):
                    st.session_state["set_rp"] = st.session_state.get("rp_open", True)   # khớp nút thu gọn trên lịch
                    st.toggle("Mở lịch dữ liệu ở khung phải",
                              key="set_rp", on_change=lambda: st.session_state.update(
                                  rp_open=st.session_state["set_rp"]),
                              help="Tắt để thu khung lịch thành dải hẹp, thêm chỗ cho biểu đồ")
                st.html("<p class='set-h'>Khác</p>")
                with st.container(key="set_rows3"):
                    st.button("In trang / lưu PDF", icon=":material/print:", width="stretch", key="set_print",
                              on_click=_menu, args=("print",))
                    st.page_link("app_pages/gioi_thieu.py", label="Giới thiệu hệ thống", icon=":material/info:")
        with st.container(key="sb_rerun"):
            st.button("rerun", key="sb_rerun_btn")          # nút ẩn: script đổi giao diện bấm để trang chạy lại
    _run_menu_action()

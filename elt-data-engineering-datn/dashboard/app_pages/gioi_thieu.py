"""Giới thiệu (trang đầu tiên).

  Banner   logo trường + câu giới thiệu + 2 nút; bên dưới là "quầy trưng bày" kiểu thực đơn số: đĩa tròn lớn chứa ảnh
           sản phẩm thật (giảm sâu nhất ngày mới nhất của từng web, F&B: món tiêu biểu từng nhóm menu), tên chữ lớn,
           thẻ giá, hàng logo để lọc theo thương hiệu, dải ảnh nhỏ; tự chuyển sau 6 giây (JavaScript trong st.html).
  Thẻ      8 thương hiệu: dải màu logo, 3 chỉ số của ngày mới nhất, ảnh sản phẩm, nút vào trang phân tích.
Ảnh sản phẩm là link công khai do chính website cung cấp (dim_product_image), không tải về máy.
"""

import json

import pandas as pd
import streamlit as st

import ui
from auth import can_view
from data import q

role = (st.session_state.get("auth") or {}).get("role", "admin")
dark = ui.mode() == "dark"
N_PER_SITE = 5

# ---------------------------------------------------------------- dữ liệu
deals = q(f"""
    with l as (select site, max(snapshot_date) as d from marts.fct_price_daily group by 1),
    c as (
        select f.site, p.product_name as name, coalesce(g.category_name, 'Khác') as grp, p.product_url as url,
               i.image_url as img, f.price_vnd as price, f.list_price_vnd as list, f.discount_pct as pct,
               f.snapshot_date as d
        from marts.fct_price_daily f
        join l on f.site = l.site and f.snapshot_date = l.d
        join marts.dim_product p using (product_key)
        join marts.dim_product_image i using (product_key)
        left join marts.dim_category g on g.category_group = p.category_group
        where f.is_discounted and f.discount_pct < 90
        qualify row_number() over (partition by f.site, left(lower(p.product_name), 14)
                                   order by f.discount_pct desc) = 1)   -- bỏ các biến thể gần trùng tên
    select * from c qualify row_number() over (partition by site order by pct desc, list desc) <= {N_PER_SITE}""")
menu = q(f"""
    with l as (select site, max(snapshot_date) as d from marts.mart_fnb_menu group by 1),
    c as (
        select m.site, m.product_name as name, m.menu_group as grp, m.product_url as url, i.image_url as img,
               m.price_vnd as price, m.list_price_vnd as list, m.discount_pct as pct, m.snapshot_date as d
        from marts.mart_fnb_menu m
        join l on m.site = l.site and m.snapshot_date = l.d
        join marts.dim_product_image i using (product_key)
        qualify row_number() over (partition by m.site, m.menu_group order by m.discount_pct desc, m.price_vnd desc) = 1)
    select * from c qualify row_number() over (partition by site order by pct desc, price desc) <= {N_PER_SITE}""")
items = pd.concat([deals, menu], ignore_index=True)

stats_sm = q("""
    with l as (select site, max(snapshot_date) as d from marts.fct_price_daily group by 1)
    select f.site, count(*) as n, avg(f.is_discounted::int) * 100 as km, max(f.discount_pct) as mx
    from marts.fct_price_daily f join l on f.site = l.site and f.snapshot_date = l.d group by 1""").set_index("site")
stats_fb = q("""
    with l as (select site, max(snapshot_date) as d from marts.mart_fnb_menu group by 1)
    select m.site, count(*) as n, sum(m.is_combo::int) as combo, median(m.price_vnd) as med
    from marts.mart_fnb_menu m join l on m.site = l.site and m.snapshot_date = l.d group by 1""").set_index("site")


def _item(r) -> dict:
    site = ui.SITE_NAME.get(r.site, r.site)
    words = str(r.name).split()
    k = 2 if len(words) > 3 else 1
    return {"site": r.site, "brand": site, "logo": ui.logo_url(site), "color": ui.site_color(site),
            "l1": " ".join(words[:k]), "l2": " ".join(words[k:]), "name": r.name, "grp": ui.menu_group(r.grp or ""),
            "url": r.url or "", "img": r.img, "price": ui.vnd(r.price), "pv": float(r.price or 0),
            "pp": float(r.pct or 0), "list": ui.vnd(r.list) if r.pct and r.pct > 0 else "",
            "pct": f"−{r.pct:.0f}%" if r.pct and r.pct > 0 else "", "d": f"{pd.Timestamp(r.d):%d/%m}"}


order = {c: i for i, c in enumerate(ui.SITE_CODE[s] for s in ui.SITES)}
items["o"] = items.site.map(order)
items = items.sort_values(["o", "pct", "price"], ascending=[True, False, False])
by = {c: [_item(r) for r in g.itertuples()] for c, g in items.groupby("site", sort=False)}
# "Tất cả": lần lượt món tốt nhất của từng thương hiệu, rồi món thứ hai...
mixed = [by[c][k] for k in range(2) for c in by if len(by[c]) > k]
brands = [{"code": c, "name": by[c][0]["brand"], "logo": by[c][0]["logo"]} for c in by]
payload = json.dumps({"all": mixed, "by": by, "brands": brands}, ensure_ascii=False).replace("</", "<\\/")

# ---------------------------------------------------------------- giao diện
BANNER = "#F3DED3" if not dark else "#1E1A33"
PLATE = "#FFFFFF" if not dark else "#F4EEE6"
st.html(f"""<style>
.stApp [data-testid="stMainBlockContainer"]{{max-width:none;padding-left:3rem;padding-right:3rem}}
.st-key-herobox{{background:{BANNER};border-radius:28px;padding:3vh 3vw 2.4vh;overflow:hidden;position:relative}}
.hz-top .ey{{display:flex;align-items:center;gap:12px}}
.hz-top .ey img{{height:46px}}
.hz-top .ey span{{font-size:13px;font-weight:700;letter-spacing:.12em;color:var(--accent);line-height:1.4}}
.hz-top h1{{font-size:clamp(26px,2.1vw,38px);font-weight:800;color:var(--ink);margin:14px 0 0;letter-spacing:-.02em;
  line-height:1.15;text-wrap:balance}}
.hz-top h1 em{{font-style:normal;color:var(--accent)}}
.hz-top p{{font-size:clamp(14px,1vw,17px);color:var(--muted);margin:10px 0 0;max-width:760px;line-height:1.6}}
#shw .cap{{position:relative;display:flex;align-items:center;gap:10px;font-size:13px;color:var(--muted);margin-bottom:.6vh}}
#shw .cap b{{font-size:12px;font-weight:700;letter-spacing:.12em;color:var(--accent)}}
#shw .cap i{{width:28px;height:1.5px;background:var(--accent);opacity:.5}}
[class*='st-key-hero_'] [data-testid='stPageLink'] a{{border-radius:999px;padding:10px 24px;border:2px solid var(--accent)}}
[class*='st-key-hero_'] [data-testid='stPageLink'] a *{{font-weight:700;font-size:15px}}
.st-key-hero_1 [data-testid='stPageLink'] a{{background:var(--accent)}}
.st-key-hero_1 [data-testid='stPageLink'] a *{{color:#fff!important}}
.st-key-hero_2 [data-testid='stPageLink'] a{{background:transparent}}
.st-key-hero_2 [data-testid='stPageLink'] a *{{color:var(--accent)!important}}
[class*='st-key-hero_'] [data-testid='stPageLink'] a:hover{{opacity:.85}}

/* quầy trưng bày */
#shw{{position:relative;margin:1vh -3vw -2.4vh;padding:3vh 3vw 2.4vh;overflow:hidden;  /* tràn sát mép banner; */
  -webkit-mask-image:linear-gradient(180deg,transparent,#000 6vh);mask-image:linear-gradient(180deg,transparent,#000 6vh)}}
/* mép trên mờ dần thay vì cắt thẳng */
/* vòng tròn mờ: JS đặt tâm ở bên trái đĩa, viền vòng đi qua tâm đĩa -> đĩa trượt theo vòng khi đổi sản phẩm */
#shw .arc{{position:absolute;border-radius:50%;pointer-events:none;
  background:conic-gradient(from 0deg,rgba(216,34,49,.42),rgba(240,122,20,.38) 25%,rgba(58,124,165,.30) 50%,
    rgba(240,122,20,.36) 75%,rgba(216,34,49,.42));
  -webkit-mask:radial-gradient(closest-side,transparent 79%,#000 80%,#000 98%,transparent 99%);
  mask:radial-gradient(closest-side,transparent 79%,#000 80%,#000 98%,transparent 99%)}}
#shw .main{{position:relative;display:grid;grid-template-columns:minmax(0,1.05fr) minmax(0,1.15fr) minmax(250px,.8fr);
  gap:3vw;align-items:center;min-height:clamp(300px,44vh,470px)}}
#shw .plate-w{{position:relative;width:min(100%,clamp(260px,38vh,430px));aspect-ratio:1;margin:0 auto}}
#shw .plate{{position:absolute;inset:0;border-radius:50%;will-change:transform,opacity;
  background:radial-gradient(circle,{PLATE} 0 58%,#EFE7DC 59% 61%,{PLATE} 62% 100%);
  box-shadow:0 26px 50px rgba(70,35,20,{.5 if dark else .2}),inset 0 0 0 1px rgba(0,0,0,.05)}}
#shw .plate img{{position:absolute;inset:16%;width:68%;height:68%;object-fit:contain;mix-blend-mode:multiply}}
#shw .plate .ph{{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;color:#9A8F84;font-size:14px}}
#shw [data-a]{{will-change:transform,opacity,filter}}
#shw .rank{{font-size:14px;font-weight:700;color:var(--accent);letter-spacing:.04em;margin-bottom:8px}}
#shw .l1{{font-size:clamp(28px,2.7vw,50px);font-weight:300;color:var(--ink);line-height:1.05;letter-spacing:-.01em}}
#shw .l2{{font-weight:800;color:var(--ink);line-height:1.08;letter-spacing:-.02em;display:-webkit-box;
  -webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}}
#shw .acts{{display:flex;gap:22px;margin-top:20px;font-size:15px;color:var(--muted)}}
#shw .acts a{{color:var(--muted);text-decoration:none;font-weight:600}}
#shw .acts a:hover{{color:var(--accent)}}
#shw .info{{background:var(--card);border-radius:22px;padding:22px 24px;box-shadow:0 14px 34px rgba(60,30,15,.12)}}
#shw .info .br{{display:flex;align-items:center;gap:10px;font-weight:700;color:var(--ink);font-size:15px}}
#shw .info .br img{{width:36px;height:36px;border-radius:9px}}
#shw .info .row{{display:flex;align-items:center;gap:8px 14px;margin:18px 0 6px;flex-wrap:wrap}}
#shw .info .pc{{font-size:clamp(26px,1.8vw,34px);font-weight:800;border-radius:14px;padding:6px 14px;line-height:1.1}}
#shw .info .pr b{{display:block;font-size:clamp(21px,1.4vw,26px);font-weight:800;color:var(--ink);line-height:1.15}}
#shw .info .pr s{{font-size:15px;color:var(--subtle)}}
#shw .info .meta{{font-size:13.5px;color:var(--muted);line-height:1.6;margin-top:10px;border-top:1px solid var(--line);
  padding-top:10px}}
#shw .bar{{display:flex;align-items:center;gap:10px;margin-top:2.4vh;flex-wrap:wrap}}
#shw .chip{{display:flex;align-items:center;gap:7px;border:1.5px solid transparent;background:var(--card);
  border-radius:999px;padding:5px 13px 5px 6px;font-size:13px;font-weight:600;color:var(--text);cursor:pointer;
  transition:.2s}}
#shw .chip img{{width:24px;height:24px;border-radius:7px}}
#shw .chip.all{{padding:5px 14px}}
#shw .chip.on{{border-color:var(--accent);color:var(--accent)}}
#shw .chip:hover{{transform:translateY(-2px)}}
@media (max-width:1760px){{#shw .chip:not(.all){{font-size:0;gap:0;padding:5px}} #shw .chip img{{width:28px;height:28px}}}}
#shw .rail{{display:flex;align-items:center;gap:12px;margin-top:1.8vh}}
#shw .nav{{width:38px;height:38px;flex:none;border-radius:50%;border:none;background:var(--card);color:var(--ink);
  font-size:20px;cursor:pointer;box-shadow:0 4px 12px rgba(60,30,15,.1)}}
#shw .thumbs{{display:flex;gap:12px;overflow:hidden;flex:1;position:relative;padding:4px 0;
  -webkit-mask-image:linear-gradient(90deg,transparent,#000 40px,#000 calc(100% - 40px),transparent);
  mask-image:linear-gradient(90deg,transparent,#000 40px,#000 calc(100% - 40px),transparent)}}
#shw .th{{flex:0 0 auto;width:104px;text-align:center;cursor:pointer;border-radius:18px;padding:8px 6px;transition:.2s}}
#shw .th .c{{width:64px;height:64px;margin:0 auto;border-radius:50%;background:{PLATE};display:flex;align-items:center;
  justify-content:center;box-shadow:0 4px 12px rgba(60,30,15,.1);overflow:hidden}}
#shw .th .c img{{width:78%;height:78%;object-fit:contain;mix-blend-mode:multiply}}
#shw .th span{{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;font-size:12px;
  color:var(--muted);margin-top:7px;line-height:1.3}}
#shw .th.on{{background:var(--card);box-shadow:0 8px 20px rgba(60,30,15,.12)}}
#shw .th.on span{{color:var(--ink);font-weight:600}}
#shw .th:hover{{transform:translateY(-3px)}}

/* thẻ thương hiệu */
[class*='st-key-lc_bc_']{{background:var(--card);border-radius:20px;padding:0 0 16px;overflow:hidden;
  box-shadow:0 6px 20px rgba(60,30,15,.07);border:1px solid var(--line)}}
[class*='st-key-lc_bc_']:hover{{box-shadow:0 16px 34px rgba(60,30,15,.15)}}
.bc .go{{padding:12px 18px 0;font-size:14px;font-weight:600;color:var(--accent)}}
[class*='st-key-lc_bc_']:hover .bc .go{{text-decoration:underline}}
.bc .st{{height:6px}}
.bc .hd{{padding:16px 18px 0}}
.bc .hd .sb{{display:inline-block;max-width:100%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;
  vertical-align:top}}
.bc .hd .ds-lock>span{{min-width:0}}
.bc .nums{{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;padding:14px 18px 4px}}
.bc .nums b{{display:block;font-size:20px;font-weight:800;color:var(--ink);line-height:1.2}}
.bc .nums span{{font-size:12px;color:var(--muted)}}
.bc .pics{{display:flex;gap:8px;padding:10px 18px 0}}
.bc .pics div{{flex:1;aspect-ratio:1;border-radius:14px;background:{PLATE};display:flex;align-items:center;
  justify-content:center;overflow:hidden}}
.bc .pics img{{width:80%;height:80%;object-fit:contain;mix-blend-mode:multiply}}
</style>""")

with st.container(key="herobox"):
    top_l, top_r = st.columns([3, 1.3], vertical_alignment="bottom")
    with top_l:
        st.html(f"""<div class='hz-top'><div class='ey'><img src='{ui.VLU_LOGO}' alt='Trường Đại học Văn Lang'>
          <span>KHÓA LUẬN TỐT NGHIỆP<br>TRƯỜNG ĐẠI HỌC VĂN LANG</span></div>
          <h1>Hệ thống ELT thu thập và phân tích <em>dữ liệu giá thương mại điện tử</em></h1>
          <p>Tự động thu thập giá công khai hằng ngày từ 5 siêu thị trực tuyến và 3 chuỗi F&amp;B, phục vụ phân tích
          và hỗ trợ ra quyết định kinh doanh.</p></div>""")
    with top_r, st.container(horizontal=True, gap="small", horizontal_alignment="right"):
        if can_view(role, "tong_quan"):
            with st.container(key="hero_1", width="content"):
                st.page_link("app_pages/tong_quan.py", label="Xem tổng quan", icon=":material/arrow_forward:")
        if can_view(role, "khuyen_mai"):
            with st.container(key="hero_2", width="content"):
                st.page_link("app_pages/khuyen_mai.py", label="Khuyến mãi", icon=":material/sell:")

    if not items.empty:
        js = f"""(() => {{
  const root = document.getElementById('shw'); if (!root) return;
  const D = JSON.parse(root.querySelector('.data').textContent);
  const $ = s => root.querySelector(s);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}})[c]);
  let brand = 'all', idx = 0, dir = 1;
  const list = () => brand === 'all' ? D.all : D.by[brand];
  function ring() {{            // bán kính R = 1,25 x đĩa; tâm vòng nằm bên trái tâm đĩa đúng R; vòng đi qua tâm đĩa
    const w = $('.plate-w'), a = $('.arc'), rb = root.getBoundingClientRect(), rp = w.getBoundingClientRect();
    const R = rp.width * 1.25, cx = rp.left - rb.left + rp.width / 2 - R, cy = rp.top - rb.top + rp.height / 2;
    const Ro = R / 0.89;          // dải màu của vòng nằm ở 83–95% bán kính phần tử
    Object.assign(a.style, {{left: (cx - Ro) + 'px', top: (cy - Ro) + 'px', width: 2 * Ro + 'px', height: 2 * Ro + 'px'}});
    return R;
  }}
  window.addEventListener('resize', ring);
  function chips() {{
    $('.bar').innerHTML = `<div class="chip all ${{brand==='all'?'on':''}}" data-b="all">Tất cả</div>` +
      D.brands.map(b => `<div class="chip ${{brand===b.code?'on':''}}" data-b="${{b.code}}" title="${{esc(b.name)}}"><img src="${{b.logo}}" alt="">${{esc(b.name)}}</div>`).join('');
    root.querySelectorAll('.chip').forEach(el => el.onclick = () => {{ brand = el.dataset.b; idx = 0; chips(); show(); }});
  }}
  function thumbs() {{
    $('.thumbs').innerHTML = list().map((it, i) =>
      `<div class="th ${{i===idx?'on':''}}" data-i="${{i}}"><div class="c"><img src="${{it.img}}" referrerpolicy="no-referrer" alt=""></div><span>${{esc(it.name)}}</span></div>`).join('');
    root.querySelectorAll('.th').forEach(el => el.onclick = () => {{ const i = +el.dataset.i; if (i === idx) return; dir = idx > i ? -1 : 1; idx = i; show(); }});
    const on = $('.th.on'), t = $('.thumbs');     // món đang chọn nằm giữa dải (đầu / cuối tự dừng ở mép)
    if (on) t.scrollTo({{left: on.offsetLeft - t.offsetLeft - t.clientWidth / 2 + on.offsetWidth / 2, behavior: 'smooth'}});
  }}
  function show() {{
    const L = list(), it = L[idx];
    const n2 = it.l2.length;
    const fs = n2 > 32 ? 'clamp(22px,1.9vw,36px)' : n2 > 16 ? 'clamp(26px,2.5vw,46px)' : 'clamp(30px,3.3vw,62px)';
    const rank = brand === 'all' ? (it.pct ? 'Mức giảm cao nhất · ' : 'Món tiêu biểu · ') + esc(it.brand)
                                 : (it.pct ? 'Hạng ' + (idx + 1) + ' về mức giảm giá' : 'Món tiêu biểu · nhóm ' + esc(it.grp));
    // đĩa: bản cũ trượt theo vòng cung lên trên rồi mờ đi, bản mới trượt từ dưới lên (quay quanh tâm vòng tròn)
    const wrap = $('.plate-w'), R = ring();
    wrap.querySelectorAll('.plate.gone').forEach(p => p.remove());        // bấm liên tiếp: bỏ ngay đĩa đang bay ra
    const old = wrap.querySelector('.plate'); if (old) old.classList.add('gone');
    const nu = document.createElement('div'); nu.className = 'plate';
    nu.innerHTML = `<img src="${{it.img}}" referrerpolicy="no-referrer" alt="${{esc(it.name)}}">`;
    wrap.appendChild(nu);
    const org = `${{-R + wrap.offsetWidth / 2}}px 50%`, ease = 'cubic-bezier(.55,0,.25,1)', s = dir;
    nu.style.transformOrigin = org;
    nu.animate([{{transform: `rotate(${{30 * s}}deg)`, opacity: 0}}, {{transform: 'rotate(0)', opacity: 1}}],
               {{duration: 1000, easing: ease}});
    if (old) {{ old.style.transformOrigin = org;
      old.animate([{{transform: 'rotate(0)', opacity: 1}}, {{transform: `rotate(${{-30 * s}}deg)`, opacity: 0}}],
                  {{duration: 1000, easing: ease, fill: 'forwards'}}).onfinish = () => old.remove(); }}
    dir = 1;
    swap($('.ttl'), `<div class="rank" data-a>${{rank}}</div><div class="l1" data-a>${{esc(it.l1)}}</div>
      <div class="l2" data-a style="font-size:${{fs}}">${{esc(it.l2)}}</div>
      <div class="acts" data-a>${{it.url ? `<a href="${{esc(it.url)}}" target="_blank" rel="noopener">Xem trên website ↗</a>` : ''}}
      <span>${{esc(it.grp)}}</span></div>`);
    const badge = it.pct ? `<div class="pc" style="color:${{it.color}};background:${{it.color}}1F" data-n="${{it.pp}}" data-f="pct">${{it.pct}}</div>` : '';
    swap($('.info'), `<div class="br" data-a><img src="${{it.logo}}" alt="">${{esc(it.brand)}}</div>
      <div class="row" data-a>${{badge}}<div class="pr"><b data-n="${{it.pv}}" data-f="vnd">${{it.price}}</b>${{it.list ? `<s>${{it.list}}</s>` : ''}}</div></div>
      <div class="meta" data-a>${{it.pct ? 'Giá khuyến mãi ghi nhận ngày ' : 'Giá niêm yết ghi nhận ngày '}}${{it.d}}<br>
      Nhóm hàng: ${{esc(it.grp) || '–'}}</div>`);
    thumbs();
  }}
  // chuyển chữ: nội dung cũ mờ + trượt lên (0,22 s), nội dung mới hiện lần lượt từng dòng: mờ -> rõ, trượt lên
  const fmt = {{pct: v => '−' + Math.round(v) + '%', vnd: v => Math.round(v).toLocaleString('vi-VN') + 'đ'}};
  function countUp(el) {{
    const to = +el.dataset.n, f = fmt[el.dataset.f], t0 = performance.now(), dur = 900;
    const step = t => {{ const p = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - p, 3);
      el.textContent = f(to * e); if (1 > p) requestAnimationFrame(step); }};
    requestAnimationFrame(step);
  }}
  function swap(box, html) {{
    const my = (box._t = (box._t || 0) + 1), olds = [...box.children];
    olds.forEach(o => o.animate([{{opacity: 1, transform: 'none', filter: 'blur(0)'}},
      {{opacity: 0, transform: 'translateY(-10px)', filter: 'blur(4px)'}}], {{duration: 220, easing: 'ease-in', fill: 'forwards'}}));
    setTimeout(() => {{
      if (box._t !== my) return;
      box.innerHTML = html;
      box.querySelectorAll('[data-a]').forEach((el, i) => el.animate(
        [{{opacity: 0, transform: 'translateY(16px)', filter: 'blur(8px)'}}, {{opacity: 1, transform: 'none', filter: 'blur(0)'}}],
        {{duration: 750, delay: 80 * i, easing: 'cubic-bezier(.22,1,.36,1)', fill: 'backwards'}}));
      box.querySelectorAll('[data-n]').forEach(countUp);
    }}, olds.length ? 210 : 0);
  }}
  $('.prev').onclick = () => {{ const n = list().length; idx = (idx - 1 + n) % n; dir = -1; show(); }};
  $('.next').onclick = () => {{ idx = (idx + 1) % list().length; show(); }};
  let hover = false; root.onmouseenter = () => hover = true; root.onmouseleave = () => hover = false;
  clearInterval(window.__shwTimer);
  window.__shwTimer = setInterval(() => {{ if (!hover && document.body.contains(root)) {{ idx = (idx + 1) % list().length; show(); }} }}, 6000);
  chips(); show();
}})();"""
        # Streamlit lọc HTML bằng DOMPurify: script phải nằm TRONG thẻ gốc, và nội dung không được có "<" đứng trước
        # chữ hoặc "/" (bị coi là HTML lồng -> xóa cả thẻ) -> viết "<" thành \x3c (cùng nghĩa trong chuỗi / regex JS).
        # Hệ quả: trong code JS KHÔNG dùng toán tử "<" / "<=" (viết ngược thành ">" / ">=").
        d_max = pd.Timestamp(items["d"].max())
        st.html(f"""<div id='shw'><div class='arc'></div>
  <div class='cap'><b>ƯU ĐÃI NỔI BẬT</b><i></i><span>Sản phẩm có mức giảm giá cao nhất tại lần thu thập gần nhất
    của từng website ({d_max:%d/%m/%Y}); chuỗi F&amp;B: món tiêu biểu theo nhóm thực đơn</span></div>
  <div class='main'><div class='plate-w'></div><div class='ttl'></div><div class='info'></div></div>
  <div class='bar'></div>
  <div class='rail'><button class='nav prev' aria-label='Trước'>‹</button><div class='thumbs'></div>
    <button class='nav next' aria-label='Sau'>›</button></div>
  <script type='application/json' class='data'>{payload}</script>
  <script>{js.replace("<", chr(92) + "x3c")}</script></div>""", unsafe_allow_javascript=True)

# ---------------------------------------------------------------- 8 thương hiệu
ui.section("Nguồn dữ liệu: 8 website bán lẻ", "Chỉ số tại lần thu thập gần nhất của từng website")
for row in (ui.SITES[:4], ui.SITES[4:]):
    for col, site in zip(st.columns(4, gap="medium"), row):
        code = ui.SITE_CODE[site]
        if code in stats_sm.index:
            s = stats_sm.loc[code]
            nums = [(ui.num(s.n), "Sản phẩm ghi nhận"), (f"{s.km:.0f}%", "Tỷ lệ khuyến mãi"),
                    (f"{s.mx:.0f}%", "Mức giảm tối đa")]
            page, qp, label = "app_pages/thuong_hieu.py", {"site": code}, "Xem phân tích chi tiết"
        elif code in stats_fb.index:
            s = stats_fb.loc[code]
            nums = [(ui.num(s.n), "Món trong thực đơn"), (ui.num(s.combo), "Combo"), (ui.vnd(s.med), "Giá trung vị")]
            page, qp, label = "app_pages/menu_fnb.py", None, "Xem thực đơn"
        else:
            continue
        pics = "".join(f"<div><img src='{it['img']}' referrerpolicy='no-referrer' alt=''></div>"
                       for it in by.get(code, [])[:3])
        key = "thuong_hieu" if "thuong_hieu" in page else "menu_fnb"
        allowed = can_view(role, key)
        with col:
            ui.link_card(f"bc_{code}", f"""<div class='bc'><div class='st' style='background:{ui.site_color(site)}'></div>
              <div class='hd'>{ui.brand_lockup(site, 40, ui.SITE_TAGLINE.get(site), 16)}</div>
              <div class='nums'>{''.join(f'<div><b>{v}</b><span>{t}</span></div>' for v, t in nums)}</div>
              <div class='pics'>{pics}</div>{f"<div class='go'>{label} →</div>" if allowed else ''}</div>""",
                         page if allowed else None, qp, label)

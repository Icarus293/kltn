"""Giỏ hàng: chọn các sản phẩm giống nhau có ở nhiều siêu thị, so tổng tiền từng nơi và phương án mua mỗi món ở nơi rẻ nhất."""

import re
import unicodedata
import pandas as pd
import streamlit as st
import ui
from data import q


def render():
    m = q("""select m.group_id, m.n_sites, m.site_name, m.product_name, m.price_vnd, m.list_price_vnd, m.discount_pct,
                    m.category_group, i.image_url
             from marts.mart_product_match m left join marts.dim_product_image i using (product_key)""")
    if m.empty:
        st.info("Chưa có dữ liệu ghép sản phẩm.")
        return
    order = {s: i for i, s in enumerate(ui.SUPERMARKETS)}
    m["o"] = m["site_name"].map(order)
    m = m.sort_values(["group_id", "price_vnd", "o"])
    # mỗi nhóm có thể có >1 sản phẩm của cùng một siêu thị -> giữ món rẻ nhất của siêu thị đó
    m = m.drop_duplicates(["group_id", "site_name"])
    groups = (m.sort_values(["group_id", "o"]).groupby("group_id")
              .agg(name=("product_name", "first"), n=("site_name", "nunique"), img=("image_url", "first"),
                   low=("price_vnd", "min")).reset_index())
    groups = groups[groups["n"] >= 2]


    def fold(s: str) -> str:
        s = unicodedata.normalize("NFD", (s or "").lower().replace("đ", "d"))
        return re.sub(r"[̀-ͯ]", "", s)


    groups["key"] = groups["name"].map(fold)
    PRESETS = {
        "Thực phẩm thiết yếu": ["gao", "dau an", "nuoc mam", "duong", "mi ", "sua tuoi", "nuoc tuong", "hat nem"],
        "Ăn vặt cuối tuần": ["snack", "banh quy", "keo", "nuoc ngot", "tra xanh", "bia", "hat dieu", "socola"],
        "Bữa sáng": ["sua", "ngu coc", "banh mi", "ca phe", "trung", "pho mai", "xuc xich", "yen mach"],
    }


    def pick(words: list[str]) -> list[str]:
        out = []
        for w in words:
            c = groups[groups["key"].str.contains(w, regex=False) & ~groups["group_id"].isin(out)]
            if len(c):
                out.append(c.sort_values(["n", "low"], ascending=[False, True]).iloc[0]["group_id"])
        return out


    labels = {r.group_id: f"{r.name} · {r.n} siêu thị" for r in groups.itertuples()}
    if "basket" not in st.session_state:
        st.session_state["basket"] = pick(PRESETS["Thực phẩm thiết yếu"])

    c1, c2 = st.columns([1, 2.2], vertical_alignment="bottom")
    preset = c1.pills("Giỏ gợi ý", list(PRESETS), key="basket_preset")
    if preset and st.session_state.get("_last_preset") != preset:
        st.session_state["basket"] = pick(PRESETS[preset])
        st.session_state["_last_preset"] = preset
    c2.multiselect("Sản phẩm trong giỏ (gõ để tìm – chỉ gồm sản phẩm có ở ít nhất 2 siêu thị)", list(labels),
                   format_func=labels.get, key="basket", max_selections=20)
    chosen = st.session_state["basket"]
    if not chosen:
        st.info("Hãy chọn vài sản phẩm hoặc một giỏ gợi ý.")
        return

    items = m[m["group_id"].isin(chosen)]
    gname = groups.set_index("group_id")["name"]
    sites = [s for s in ui.SUPERMARKETS if s in set(items["site_name"])]
    price = (items.pivot_table(index="group_id", columns="site_name", values="price_vnd", aggfunc="min")
             .reindex(chosen).astype(float))

    # ---------------------------------------------------------------- tóm tắt
    full = [s for s in sites if price[s].notna().all()]
    best_split = price.min(axis=1).sum()
    totals = {s: price[s].sum() for s in sites}
    cover = {s: int(price[s].notna().sum()) for s in sites}
    common = price.dropna()                         # các món có ở mọi siêu thị đang có trong giỏ
    cheapest_full = min(full, key=totals.get) if full else None
    tiles = [dict(label="Sản phẩm trong giỏ", value=str(len(chosen)),
                  sub=f"{len(common)} sản phẩm có ở cả {len(sites)} siêu thị")]
    if cheapest_full:
        worst = max(full, key=totals.get)
        tiles.append(dict(label="Tổng thấp nhất khi mua cả giỏ một nơi", value=cheapest_full,
                          sub=f"{ui.vnd(totals[cheapest_full])} · cao nhất: {worst} {ui.vnd(totals[worst])} "
                              f"(chênh lệch {ui.vnd(totals[worst] - totals[cheapest_full])})"))
    tiles.append(dict(label="Mua tách: mỗi sản phẩm ở nơi giá thấp nhất", value=ui.vnd(best_split),
                      sub=(f"thấp hơn {ui.vnd(totals[cheapest_full] - best_split)} so với mua cả giỏ ở {cheapest_full}"
                           if cheapest_full else "có sản phẩm chỉ bán ở một số nơi")))
    ui.kpi_tiles(tiles)

    # ---------------------------------------------------------------- hóa đơn
    CSS = """<style>
    .rcs{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:18px;align-items:start}
    .rc{position:relative;background:#FFFEFA;border:1px solid #E7E5E4;padding:16px 16px 22px;font-family:'JetBrains Mono',monospace;
      font-size:12px;color:#27272A;box-shadow:0 6px 16px rgba(0,0,0,.06);margin-bottom:10px}
    .rc:after{content:"";position:absolute;left:-1px;right:-1px;bottom:-9px;height:9px;
      background:radial-gradient(circle at 7px 0,#FFFEFA 6.5px,transparent 7px) -1px 0/14px 9px repeat-x}
    .rc.best{outline:2px solid #0F766E;outline-offset:-2px}
    .rc .hd{text-align:center;border-bottom:1px dashed #A8A29E;padding-bottom:8px;margin-bottom:8px}
    .rc .hd img{height:38px;max-width:110px;object-fit:contain}
    .rc .hd b{display:block;font-family:'Be Vietnam Pro',sans-serif;font-size:14px;margin-top:4px}
    .rc .it{display:flex;justify-content:space-between;gap:8px;padding:2px 0}
    .rc .it span:first-child{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:68%}
    .rc .it.miss{color:#A8A29E;text-decoration:line-through}
    .rc .it .d{color:#0F766E}
    .rc .tt{border-top:1px dashed #A8A29E;margin-top:8px;padding-top:8px;display:flex;justify-content:space-between;
      font-size:15px;font-weight:800}
    .rc .nt{font-size:11px;color:#78716C;margin-top:4px;text-align:center}
    .rc .tag{position:absolute;top:10px;right:-4px;background:#0F766E;color:#fff;font-family:'Be Vietnam Pro',sans-serif;
      font-weight:800;font-size:11px;padding:3px 9px;border-radius:6px 0 0 6px}
    </style>"""


    def receipt(title, logo, rows, total, note, best=False, tag=None):
        lines = "".join(
            f"<div class='it{' miss' if p is None else ''}'><span>{ui.esc(n)}</span>"
            f"<span{' class=d' if (d or 0) >= 1 else ''}>{'—' if p is None else ui.num(p)}</span></div>"
            for n, p, d in rows)
        return (f"<div class='rc{' best' if best else ''}'>{f'<div class=tag>{tag}</div>' if tag else ''}"
                f"<div class='hd'>{f'<img src={logo}>' if logo else ''}<b>{ui.esc(title)}</b>Tạm tính</div>{lines}"
                f"<div class='tt'><span>TỔNG</span><span>{ui.num(total)}đ</span></div><div class='nt'>{note}</div></div>")


    cards = []
    rank = sorted(sites, key=lambda s: (-cover[s], totals[s]))
    for s in rank:
        rows = []
        for gid in chosen:
            r = items[(items["group_id"] == gid) & (items["site_name"] == s)]
            rows.append((gname[gid], None if r.empty else float(r["price_vnd"].iloc[0]),
                         None if r.empty else r["discount_pct"].iloc[0]))
        miss = len(chosen) - cover[s]
        note = "Có đủ các sản phẩm" if miss == 0 else f"Không bán {miss} sản phẩm (gạch ngang)"
        cards.append(receipt(s, ui.logo_url(s), rows, totals[s], note, best=(s == cheapest_full),
                             tag="Tổng thấp nhất" if s == cheapest_full else None))
    split_rows = []
    for gid in chosen:
        p = price.loc[gid].dropna()
        s = p.idxmin()
        split_rows.append((f"{gname[gid]} @{s.split()[0]}", float(p.min()), None))
    cards.insert(0, receipt("Mua tách theo nơi rẻ nhất", None, split_rows, best_split,
                            "Mỗi món mua ở nơi có giá thấp nhất · @ = siêu thị", tag="Tổng tối thiểu"))
    st.html(CSS + "<div class='rcs'>" + "".join(cards) + "</div>")

    # ---------------------------------------------------------------- chi tiết món
    with ui.card():
        ui.card_title("Giá từng sản phẩm ở mỗi siêu thị", "Ô tô màu = giá thấp nhất của sản phẩm đó")
        view = price.copy()
        names = [gname[g] for g in view.index]
        view.index = [n if names.count(n) == 1 else f"{n} ({i + 1})" for i, n in enumerate(names)]   # Styler cần nhãn không trùng
        low = view.eq(view.min(axis=1), axis=0).to_numpy()      # ô giá thấp nhất mỗi dòng (tính trên số gốc)
        shown = view.map(ui.vnd)                                  # hiển thị dạng chữ: ô trống = "–" (không hiện None)
        st.dataframe(shown.style.apply(lambda col: ["background-color: rgba(15,118,110,0.18)" if low[i, shown.columns.get_loc(col.name)]
                                                    else "" for i in range(len(col))], axis=0),
                     alt="Giá từng món ở mỗi siêu thị")
        st.caption("Giá bán ở lần thu thập mới nhất của mỗi siêu thị (đã gồm khuyến mãi, chưa gồm phí giao hàng). "
                   "Sản phẩm giống nhau được ghép tự động theo tên và quy cách – có thể còn sai sót nhỏ.")

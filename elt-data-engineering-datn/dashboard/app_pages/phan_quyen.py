"""Tài khoản & phân quyền (chỉ Quản trị): danh sách tài khoản, các vai trò (RBAC) và ma trận vai trò × trang.

Chỉ hiển thị, không sửa: tài khoản khai báo trong DASHBOARD_USERS (docker/.env), quyền theo trang ở auth.PAGE_ROLES,
quyền xuất Excel ở auth.EXPORT_ROLES.
"""

import streamlit as st

import ui
from auth import EXPORT_ROLES, PAGE_ROLES, ROLES, load_users

ui.page_header("Tài khoản & phân quyền", eyebrow="Quản trị")

PAGE_TITLES = {"gioi_thieu": "Giới thiệu", "tong_quan": "Tổng quan", "thuong_hieu": "Phân tích từng siêu thị", "so_sanh": "So sánh siêu thị",
               "cung_san_pham": "So giá cùng mặt hàng", "khuyen_mai": "Khuyến mãi",
               "bien_dong_gia": "Biến động & nhịp độ giá", "menu_fnb": "Menu F&B",
               "hang_hoa": "Tổng quan hàng hóa", "het_hang": "Tình trạng hết hàng",
               "chung_loai": "Sản phẩm mới & ngừng bán", "quan_tam": "Mức độ quan tâm",
               "chat_luong": "Giám sát vận hành", "phan_quyen": "Tài khoản & phân quyền"}
users = load_users()
by_role: dict[str, list[str]] = {}
for u, v in users.items():
    by_role.setdefault(v["role"], []).append(u)

# ---------------------------------------------------------------- vai trò
with ui.card():
    ui.card_title(f"{len(ROLES)} vai trò, {len(users)} tài khoản", "Mỗi vai trò chỉ thấy các trang phục vụ công việc của mình")
    rows = "".join(
        f"<tr><td><b>{ui.esc(label)}</b><br><span class='sb'>{ui.esc(title)}</span></td><td>{ui.esc(desc)}</td>"
        f"<td class='n'>{sum(r in roles for roles in PAGE_ROLES.values())}</td>"
        f"<td class='c'>{'✓' if r in EXPORT_ROLES else '–'}</td>"
        f"<td>{', '.join(f'<code>{ui.esc(u)}</code>' for u in by_role.get(r, [])) or '–'}</td></tr>"
        for r, (label, title, desc) in ROLES.items())
    st.html("""<style>.rt{width:100%;border-collapse:collapse;font-size:13px}.rt th{text-align:left;font-weight:600;
      color:var(--subtle);font-size:12px;padding:6px 8px;border-bottom:1px solid var(--line)}.rt td{padding:9px 8px;
      border-bottom:1px solid var(--line2);color:var(--text);vertical-align:top;line-height:1.45}.rt .sb{color:var(--subtle);
      font-size:12px}.rt .n{text-align:right}.rt .c{text-align:center}.rt code{font-size:12px;background:var(--line2);
      padding:1px 6px;border-radius:6px;color:var(--ink)}</style><table class='rt'><tr><th style='width:22%'>Vai trò · chức danh</th>
      <th>Dùng dashboard để</th><th class='n'>Số trang</th><th class='c'>Xuất Excel</th><th>Tài khoản</th></tr>"""
            + rows + "</table>")

# ---------------------------------------------------------------- ma trận
with ui.card():
    ui.card_title("Ma trận phân quyền", None)
    head = "".join(f"<th class='c'>{ui.esc(ROLES[r][0])}</th>" for r in ROLES)
    body = "".join(
        f"<tr><td>{ui.esc(PAGE_TITLES.get(p, p))}</td>"
        + "".join(f"<td class='c'>{'✓' if r in PAGE_ROLES[p] else ''}</td>" for r in ROLES) + "</tr>"
        for p in PAGE_ROLES)
    body += ("<tr class='ex'><td>Xuất Excel</td>" + "".join(f"<td class='c'>{'✓' if r in EXPORT_ROLES else ''}</td>"
                                                            for r in ROLES) + "</tr>")
    st.html("""<style>.mx{width:100%;border-collapse:collapse;font-size:12.5px}.mx th{font-weight:600;color:var(--subtle);
      font-size:11.5px;padding:6px 4px;border-bottom:1px solid var(--line);vertical-align:bottom;line-height:1.3}
      .mx td{padding:7px 4px;border-bottom:1px solid var(--line2);color:var(--text)}.mx .c{text-align:center;width:8.5%}
      .mx td.c{color:var(--down);font-weight:700}.mx tr.ex td{border-top:1px solid var(--line);font-weight:600}</style>
      <table class='mx'><tr><th style='text-align:left'>Trang</th>""" + head + "</tr>" + body + "</table>")


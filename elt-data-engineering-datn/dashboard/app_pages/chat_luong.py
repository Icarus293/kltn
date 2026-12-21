"""Giám sát vận hành (dành cho quản trị hệ thống): sơ đồ luồng xử lý kèm trạng thái, số ngày vận hành liên tục,
trạng thái thu thập từng website, dòng thời gian thu thập trong ngày (Gantt), số dòng nạp và thời gian thu thập theo
ngày, bảng chi tiết. Trang này được dùng tên kỹ thuật (DAG, bảng raw / marts)."""

import pandas as pd
import streamlit as st

import ui
from data import q

ui.page_header("Giám sát vận hành", eyebrow="Quản trị",
               chips=["DAG <b>crawl_fnb</b> chạy mỗi giờ 05:05–23:05"])

df = q("select * from marts.mart_crawl_quality order by snapshot_date, site_name")
df["snapshot_date"] = pd.to_datetime(df["snapshot_date"])
last_day = df["snapshot_date"].max()
last = df[df["snapshot_date"] == last_day].set_index("site_name")
days = sorted(df["snapshot_date"].unique())
streak = 1
for a, b in zip(days[::-1], days[::-1][1:]):
    if (a - b).days != 1:
        break
    streak += 1
bad_today = int((last["failed_count"] + last["skipped_count"]).sum())
meta = q("select max(exported_at) as t, sum(row_count) as n, count(*) as k from _meta").iloc[0]

# ---------------------------------------------------------------- KPI
ui.kpi_tiles([
    dict(label="Ngày vận hành liên tục", value=f"{streak} ngày", sub=f"từ {days[-streak]:%d/%m} – không ngắt quãng",
         ),
    dict(label="Dòng nạp vào raw (tổng)", value=ui.num(df["rows_loaded"].sum()), sub=f"{len(days)} ngày · 8 website",
         spark=df.groupby("snapshot_date")["rows_loaded"].sum().tolist(), color=None),
    dict(label=f"Danh mục thành công {last_day:%d/%m}", value=f"{int(last['success_count'].sum())}/{int(last['category_count'].sum())}",
         sub="đủ danh mục" if bad_today == 0 else f"{bad_today} danh mục lỗi / bỏ qua",
         spark=df.groupby("snapshot_date")["success_rate_pct"].mean().tolist(), color=None),
    dict(label=f"Thời gian thu thập {last_day:%d/%m}", value=ui.num(last["crawl_minutes"].sum(), 0) + " phút",
         sub="cộng dồn 8 website (chạy song song 3 trình duyệt)",
         spark=df.groupby("snapshot_date")["crawl_minutes"].sum().tolist(), color=None),
])

# ---------------------------------------------------------------- sơ đồ luồng
ok = bad_today == 0
nodes = [
    ("Airflow", "lịch mỗi giờ 05:05–23:05", True),
    ("Selenium Grid", "8 website · 3 Chrome song song", ok),
    ("HTML gốc", "data/raw/fnb/<ngày>", True),
    ("PostgreSQL raw", f"{ui.num(last['rows_loaded'].sum())} dòng hôm nay", ok),
    ("dbt", "staging → intermediate → marts + test", True),
    ("DuckDB", f"{int(meta.k)} bảng · {pd.Timestamp(meta.t).tz_convert('Asia/Ho_Chi_Minh') if pd.Timestamp(meta.t).tzinfo else pd.Timestamp(meta.t):%H:%M %d/%m}", True),
    ("Dashboard · Telegram", "Streamlit · bản tin & cảnh báo", True),
]
flow = "".join(
    f"<div class='nd {'ok' if good else 'warn'}'><div class='dot'></div><div class='t'>{ui.esc(n)}</div>"
    f"<div class='x'>{ui.esc(x)}</div></div>" + ("<div class='ar'><i></i></div>" if i < len(nodes) - 1 else "")
    for i, (n, x, good) in enumerate(nodes))
st.html("""<style>
.flw{display:flex;align-items:stretch;margin:8px 0 6px;overflow-x:auto;padding:2px}
.nd{flex:1;min-width:118px;border-radius:12px;padding:12px 12px 10px;background:var(--card);border:1px solid var(--line)}
.nd .dot{width:8px;height:8px;border-radius:50%;background:#16A34A;margin-bottom:8px}
.nd.warn{border-color:#F59E0B}.nd.warn .dot{background:#D97706}
.nd .t{font-weight:700;color:var(--ink);font-size:13px}.nd .x{font-size:11px;color:var(--subtle);margin-top:2px;line-height:1.35}
.ar{width:26px;flex:none;display:flex;align-items:center;justify-content:center;color:var(--faint);font-size:14px}
.ar i{display:none}.ar:after{content:"→"}
</style><div class='flw'>""" + flow + "</div>")


# ---------------------------------------------------------------- thẻ từng website
rows = []
for site in [s for s in ui.SITES if s in last.index]:
    r = last.loc[site]
    bad = int(r.skipped_count + r.failed_count)
    cov = "–" if pd.isna(r.avg_coverage_pct) else ui.pct(r.avg_coverage_pct, 0)
    stc = ui.STATUS["ok"] if bad == 0 else ui.STATUS["warn"]
    rows.append(f"""<tr><td>{ui.brand_lockup(site, 24, None, 13)}</td>
      <td><span class='ds-dot' style='background:{stc}'></span> {'Bình thường' if bad == 0 else f'{bad} danh mục lỗi / bỏ qua'}</td>
      <td class='n'>{int(r.success_count)}/{int(r.category_count)}</td><td class='n'>{ui.num(r.rows_loaded)}</td>
      <td class='n'>{ui.num(r.crawl_minutes, 1)}</td><td class='n'>{int(r.attempt_count)}</td><td class='n'>{cov}</td></tr>""")
with ui.card():
    ui.card_title(f"Trạng thái thu thập ngày {last_day:%d/%m/%Y}",
                  "Độ phủ = số sản phẩm lấy được / tổng số website công bố (chỉ web có công bố tổng số)")
    st.html("""<style>.stt{width:100%;border-collapse:collapse;font-size:13px}.stt th{text-align:left;font-weight:600;
      color:var(--subtle);font-size:12px;padding:6px 8px;border-bottom:1px solid var(--line)}.stt td{padding:8px;border-bottom:1px solid var(--line2);
      color:var(--text)}.stt .n{text-align:right;font-variant-numeric:tabular-nums}.stt th.n{text-align:right}</style>
      <table class='stt'><tr><th>Website</th><th>Trạng thái</th><th class='n'>Danh mục thành công</th>
      <th class='n'>Dòng nạp</th><th class='n'>Phút thu thập</th><th class='n'>Lần thử</th><th class='n'>Độ phủ</th></tr>"""
            + "".join(rows) + "</table>")

# ---------------------------------------------------------------- Gantt trong ngày
with ui.card():
    ui.card_title(f"Dòng thời gian thu thập ngày {last_day:%d/%m/%Y}",
                  "Từ lúc bắt đầu danh mục đầu tiên đến lúc xong danh mục cuối cùng của mỗi website (giờ Việt Nam)")
    g = last.reset_index()[["site_name", "first_started_at", "last_finished_at"]].dropna()
    for c in ("first_started_at", "last_finished_at"):
        g[c] = pd.to_datetime(g[c], utc=True).dt.tz_convert("Asia/Ho_Chi_Minh")
    g = g.sort_values("first_started_at")
    hour = lambda x: x.hour + x.minute / 60 + x.second / 3600  # noqa: E731
    lo = int(min(hour(x) for x in g["first_started_at"]))
    names = g["site_name"].tolist()
    ui.chart({
        "grid": {"left": 8, "right": 24, "top": 8, "bottom": 8, "containLabel": True},
        "tooltip": {"trigger": "item"},
        "xAxis": {"type": "value", "min": lo, "max": max(lo + 2, int(max(hour(x) for x in g["last_finished_at"])) + 1),
                  "interval": 1, "axisLabel": {"formatter": "{value}h"}},
        "yAxis": {"type": "category", "data": names, "inverse": True, "axisTick": {"show": False}},
        "series": [
            {"type": "bar", "stack": "t", "silent": True, "itemStyle": {"color": "transparent"},
             "data": [round(hour(r.first_started_at), 3) for r in g.itertuples()], "barWidth": 16},
            {"type": "bar", "stack": "t", "barWidth": 16, "name": "Thời gian thu thập",
             "data": [{"value": round(max(hour(r.last_finished_at) - hour(r.first_started_at), 0.03), 3),
                       "itemStyle": ui.site_style(r.site_name, borderRadius=4),
                       "name": f"{r.site_name}: {r.first_started_at:%H:%M} → {r.last_finished_at:%H:%M}"}
                      for r in g.itertuples()],
             "tooltip": {"formatter": "{b}"}},
        ],
    }, height=70 + 34 * len(names), alt="Khoảng thời gian thu thập của từng website trong ngày")

# ---------------------------------------------------------------- theo ngày
df["ngay"] = df["snapshot_date"].dt.strftime("%d/%m")
left, right = st.columns(2, gap="medium")
for col, value, title, fmt in [
    (left, "rows_loaded", "Số dòng nạp vào raw mỗi ngày", "localized"),
    (right, "crawl_minutes", "Thời gian thu thập mỗi ngày (phút, cộng dồn các website)", "localized"),
]:
    with col:
        with ui.card(height="stretch"):
            ui.card_title(title)
            wide = df.pivot_table(index="ngay", columns="site_name", values=value, sort=False).reset_index()
            sites = [s for s in ui.SITES if s in wide.columns]
            ui.chart({
                "dataset": {"source": wide},
                "legend": {"top": 0, "icon": "roundRect", "itemWidth": 10},
                "grid": {"left": 8, "right": 8, "top": 56, "bottom": 8, "containLabel": True},
                "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}, "valueFormatter": fmt},
                "xAxis": {"type": "category"},
                "yAxis": {"type": "value", "axisLabel": {"formatter": "compact"}},
                "series": [{"type": "bar", "name": s, "stack": "all", "encode": {"x": "ngay", "y": s},
                            "itemStyle": ui.site_style(s)} for s in sites],
            }, height=330, alt=title)

with st.expander("Chi tiết từng ngày, từng website", icon=":material/table:"):
    view = df.sort_values(["snapshot_date", "site_name"], ascending=[False, True])[
        ["snapshot_date", "site_name", "category_count", "success_count", "skipped_count", "failed_count",
         "success_rate_pct", "rows_loaded", "avg_coverage_pct", "crawl_minutes", "attempt_count"]].copy()
    st.dataframe(view, hide_index=True, alt="Chi tiết chất lượng thu thập",
                 column_config={
                     "snapshot_date": st.column_config.DateColumn("Ngày", format="DD/MM/YYYY"),
                     "site_name": "Website", "category_count": "Danh mục", "success_count": "Thành công",
                     "skipped_count": "Bỏ qua", "failed_count": "Lỗi",
                     "success_rate_pct": st.column_config.ProgressColumn("Tỉ lệ thành công", format="%.0f%%",
                                                                         min_value=0, max_value=100),
                     "rows_loaded": st.column_config.NumberColumn("Dòng nạp", format="localized"),
                     "avg_coverage_pct": st.column_config.NumberColumn("Độ phủ (%)", format="%.1f",
                                                                       help="Chỉ web công bố tổng số"),
                     "crawl_minutes": st.column_config.NumberColumn("Phút thu thập", format="%.1f"),
                     "attempt_count": st.column_config.NumberColumn("Lần thử", help="Gồm cả lượt thử lại trong ngày"),
                 })
    ui.excel_button(df.drop(columns="ngay").sort_values(["snapshot_date", "site_name"], ascending=[False, True]),
                    "Chất lượng thu thập", {
        "snapshot_date": "Ngày", "site_name": "Website", "category_count": "Danh mục", "success_count": "Thành công",
        "skipped_count": "Bỏ qua", "failed_count": "Lỗi", "success_rate_pct": "Tỉ lệ thành công (%)",
        "rows_loaded": "Dòng nạp", "avg_coverage_pct": "Độ phủ trung bình (%)", "min_coverage_pct": "Độ phủ thấp nhất (%)",
        "crawl_minutes": "Phút thu thập", "attempt_count": "Lần thử"})

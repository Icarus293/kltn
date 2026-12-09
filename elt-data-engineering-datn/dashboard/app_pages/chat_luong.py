"""Chất lượng pipeline: tỉ lệ danh mục thu thập thành công, số dòng nạp, thời gian cào theo ngày."""

import pandas as pd
import streamlit as st

import ui
from data import q

ui.page_header("Chất lượng pipeline", ":material/monitor_heart:", "mỗi ngày, mỗi website (từ nhật ký thu thập)")

df = q("select * from marts.mart_crawl_quality order by snapshot_date, site_name")
last_day = df["snapshot_date"].max()
last = df[df["snapshot_date"] == last_day].set_index("site_name")

grid = st.grid(3, gap="medium", min_column_width=280)
for site in [s for s in ui.SITES if s in set(df["site_name"])]:
    with grid.container(border=True, height="stretch"):
        if site not in last.index:
            st.markdown(f"{ui.SITE_ICONS[site]} **{site}**")
            st.caption("Chưa có dữ liệu")
            continue
        r = last.loc[site]
        bad = int(r.skipped_count + r.failed_count)
        st.markdown(f"{ui.SITE_ICONS[site]} **{site}** · {pd.Timestamp(last_day):%d/%m}  \n"
                    + (":green-badge[:material/check_circle: Đủ danh mục]" if bad == 0
                       else f":orange-badge[:material/warning: {bad} danh mục lỗi / bỏ qua]"))
        st.echarts_chart(ui.gauge(r.success_rate_pct, "thành công", ui.site_color(site)), height=200,
                         alt=f"{site}: {r.success_rate_pct:.0f}% danh mục thu thập thành công")
        a, b = st.columns(2)
        a.metric("Dòng nạp", ui.num(r.rows_loaded))
        b.metric("Phút cào", ui.num(r.crawl_minutes, 1))

df["ngay"] = pd.to_datetime(df["snapshot_date"]).dt.strftime("%d/%m")
left, right = st.columns(2, gap="medium")
for col, value, title, icon, fmt in [
    (left, "rows_loaded", "Số dòng nạp vào raw mỗi ngày", ":material/database:", "%,d dòng"),
    (right, "crawl_minutes", "Thời gian cào mỗi ngày (phút)", ":material/timer:", "%.1f phút"),
]:
    with col.container(border=True, height="stretch"):
        ui.card_title(title, None, icon)
        wide = df.pivot_table(index="ngay", columns="site_name", values=value, sort=False).reset_index()
        sites = [s for s in ui.SITES if s in wide.columns]
        st.echarts_chart({
            "dataset": {"source": wide},
            "legend": {"top": 0},
            "grid": {"left": 8, "right": 8, "top": 36, "bottom": 8, "containLabel": True},
            "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}, "valueFormatter": fmt},
            "xAxis": {"type": "category"},
            "yAxis": {"type": "value", "axisLabel": {"formatter": "compact"}},
            "series": [{"type": "bar", "name": s, **({"stack": "all"} if value == "rows_loaded" else {}),
                        "encode": {"x": "ngay", "y": s}, "itemStyle": {"color": ui.site_color(s)}} for s in sites],
        }, height=300, alt=title)

with st.container(border=True):
    ui.card_title("Chi tiết", None, ":material/table:")
    view = df.sort_values(["snapshot_date", "site_name"], ascending=[False, True])[
        ["snapshot_date", "site_name", "category_count", "success_count", "skipped_count", "failed_count",
         "success_rate_pct", "rows_loaded", "avg_coverage_pct", "crawl_minutes", "attempt_count"]].copy()
    view["avg_coverage_pct"] = view["avg_coverage_pct"].map(ui.pct)
    st.dataframe(ui.fmt_table(view, ints=["rows_loaded"]), hide_index=True, alt="Chi tiết chất lượng thu thập",
                 column_config={
                     "snapshot_date": st.column_config.DateColumn("Ngày", format="DD/MM/YYYY"),
                     "site_name": "Website", "category_count": "Danh mục", "success_count": "Thành công",
                     "skipped_count": "Bỏ qua", "failed_count": "Lỗi",
                     "success_rate_pct": st.column_config.ProgressColumn("Tỉ lệ thành công", format="%.0f%%",
                                                                         min_value=0, max_value=100),
                     "rows_loaded": "Dòng nạp",
                     "avg_coverage_pct": st.column_config.Column("Độ phủ", help="Chỉ Lotte Mart công bố tổng số"),
                     "crawl_minutes": st.column_config.NumberColumn("Phút cào", format="%.1f"),
                     "attempt_count": st.column_config.NumberColumn("Lần thử", help="Gồm cả lượt thử lại trong ngày"),
                 })
    ui.excel_button(df.sort_values(["snapshot_date", "site_name"], ascending=[False, True]),
                    "Chất lượng thu thập", {
        "snapshot_date": "Ngày", "site_name": "Website", "category_count": "Danh mục", "success_count": "Thành công",
        "skipped_count": "Bỏ qua", "failed_count": "Lỗi", "success_rate_pct": "Tỉ lệ thành công (%)",
        "rows_loaded": "Dòng nạp", "avg_coverage_pct": "Độ phủ TB (%)", "min_coverage_pct": "Độ phủ thấp nhất (%)",
        "crawl_minutes": "Phút cào", "attempt_count": "Lần thử"})

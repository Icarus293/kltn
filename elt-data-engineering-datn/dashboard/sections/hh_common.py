"""Dùng chung cho nhóm trang Phân tích hàng hóa: ngày tham chiếu theo lịch dữ liệu, vạch đánh dấu ngày đã chọn."""

import pandas as pd
import streamlit as st

import ui
from data import LATEST, q, selected_snapshot


def bounds(table: str) -> tuple:
    r = q(f"select min(snapshot_date) as a, max(snapshot_date) as b from marts.{table}").iloc[0]
    return pd.Timestamp(r.a).date(), pd.Timestamp(r.b).date()


def ref_date(table: str, note: str = "") -> object | None:
    """Ngày phân tích = ngày chọn ở lịch (mặc định: lần thu thập mới nhất của bảng). Ngày nằm ngoài khoảng bảng có
    dữ liệu -> báo và trả None."""
    lo, hi = bounds(table)
    d = selected_snapshot()
    if d == LATEST:
        return hi
    if d < lo or d > hi:
        st.info(f"Chưa có dữ liệu cho ngày {d:%d/%m/%Y} – bảng này có từ {lo:%d/%m} đến {hi:%d/%m}. {note}",
                icon=":material/event_busy:")
        return None
    return d


def mark_day(label: str) -> dict:
    """markLine dọc tại ngày đang chọn (trục danh mục dạng dd/mm)."""
    return {"symbol": "none", "silent": True, "data": [{"xAxis": label}],
            "lineStyle": {"color": ui.T("muted"), "type": "dashed", "width": 1},
            "label": {"formatter": "ngày chọn", "color": ui.T("muted"), "fontSize": 11}}


def ddmm(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s).dt.strftime("%d/%m")

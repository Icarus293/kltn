"""Cảnh báo qua Telegram: tác vụ lỗi, số sản phẩm bất thường (dấu hiệu website đổi cấu trúc), bản tin giá hằng ngày.

Cấu hình trong docker/.env (KHÔNG commit):
    TELEGRAM_BOT_TOKEN=123456:ABC...     # token do @BotFather cấp
    TELEGRAM_CHAT_ID=123456789           # id cuộc trò chuyện nhận tin (người dùng hoặc nhóm)
Thiếu một trong hai biến -> chỉ in nội dung ra log, không gửi (hệ thống vẫn chạy bình thường).

Mỗi cảnh báo bất thường / bản tin chỉ gửi 1 lần cho mỗi (ngày, loại, khóa) – ghi vào raw._alert_log – để lượt
chạy mỗi giờ không gửi lặp. Thử gửi tay trong container:  python -m fnb.alerts "Xin chào"
"""

from __future__ import annotations

import html
import os
import sys
from datetime import date

import requests

API = "https://api.telegram.org/bot{token}/sendMessage"
MAX_LEN = 4000  # Telegram giới hạn 4096 ký tự / tin

# Ngưỡng phát hiện bất thường số lượng
MIN_MEDIAN = 20       # chỉ xét danh mục có trung vị 7 ngày từ 20 sản phẩm trở lên
DROP_RATIO = 0.5      # hôm nay < 50% trung vị -> bất thường
MIN_HISTORY_DAYS = 2  # cần ít nhất 2 ngày lịch sử

ALERT_LOG_DDL = """
CREATE TABLE IF NOT EXISTS raw._alert_log (
    alert_date  date        NOT NULL,
    kind        text        NOT NULL,   -- task_failed | anomaly | digest
    key         text        NOT NULL,   -- vd. site/category
    sent        boolean     NOT NULL,   -- false = chưa cấu hình Telegram, chỉ ghi log
    created_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (alert_date, kind, key)
);
"""


def esc(s) -> str:
    return html.escape(str(s), quote=False)


def send_telegram(text: str) -> bool:
    """Gửi một tin (HTML). Trả True nếu gửi được; không cấu hình hoặc lỗi mạng -> False, không ném lỗi."""
    token, chat_id = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        print("[CẢNH BÁO – chưa cấu hình Telegram, chỉ in ra log]\n" + text)
        return False
    ok = True
    for i in range(0, len(text), MAX_LEN):
        try:
            r = requests.post(API.format(token=token), timeout=20, data={
                "chat_id": chat_id, "text": text[i:i + MAX_LEN], "parse_mode": "HTML",
                "disable_web_page_preview": "true"})
            if r.status_code != 200:
                # không in URL (chứa token)
                print(f"Telegram trả {r.status_code}: {r.text[:300]}")
                ok = False
        except requests.RequestException as exc:
            print(f"Không gửi được Telegram: {type(exc).__name__}")
            ok = False
    return ok


def _claim(conn, day: date, kind: str, key: str) -> bool:
    """Ghi nhận (ngày, loại, khóa). True nếu CHƯA gửi thành công lần nào -> được phép gửi.
    Chưa cấu hình Telegram / gửi lỗi thì sent vẫn false -> lượt sau thử gửi lại."""
    with conn.cursor() as cur:
        cur.execute(ALERT_LOG_DDL)
        cur.execute("INSERT INTO raw._alert_log (alert_date, kind, key, sent) VALUES (%s, %s, %s, false) "
                    "ON CONFLICT DO NOTHING", (day, kind, key))
        cur.execute("SELECT sent FROM raw._alert_log WHERE alert_date = %s AND kind = %s AND key = %s",
                    (day, kind, key))
        sent = cur.fetchone()[0]
    conn.commit()
    return not sent


def _mark_sent(conn, day: date, kind: str, key: str) -> None:
    with conn.cursor() as cur:
        cur.execute("UPDATE raw._alert_log SET sent = true WHERE alert_date = %s AND kind = %s AND key = %s",
                    (day, kind, key))
    conn.commit()


# --------------------------------------------------------------------------- 1. tác vụ lỗi
def task_failure_alert(context) -> None:
    """on_failure_callback của Airflow: gọi khi tác vụ lỗi sau khi đã hết số lần thử lại."""
    ti = context.get("task_instance")
    exc = context.get("exception")
    task = ti.task_id + (f"[{ti.map_index}]" if getattr(ti, "map_index", -1) >= 0 else "")
    text = (f"🔴 <b>Tác vụ lỗi</b>\n"
            f"DAG: <code>{esc(ti.dag_id)}</code>\n"
            f"Tác vụ: <code>{esc(task)}</code> (lần thử {ti.try_number})\n"
            f"Lượt: <code>{esc(context.get('run_id'))}</code>\n"
            f"Lỗi: {esc(str(exc)[:600]) if exc else '(xem log)'}")
    log_url = getattr(ti, "log_url", None)
    if log_url:
        text += f'\n<a href="{esc(log_url)}">Mở log trên Airflow</a>'
    send_telegram(text)


# --------------------------------------------------------------------------- 2. bất thường số lượng
ANOMALY_SQL = """
WITH today AS (
    SELECT site, category, count(*) AS n FROM raw.fnb_product_snapshot
    WHERE snapshot_date = %(d)s GROUP BY 1, 2
), hist AS (
    SELECT site, category, snapshot_date, count(*) AS n FROM raw.fnb_product_snapshot
    WHERE snapshot_date BETWEEN %(d)s - 7 AND %(d)s - 1 GROUP BY 1, 2, 3
), med AS (
    SELECT site, category, percentile_cont(0.5) WITHIN GROUP (ORDER BY n) AS m, count(*) AS days
    FROM hist GROUP BY 1, 2
), log AS (       -- nhật ký hôm nay: lần thành công gần nhất (số website công bố) + đã bỏ cuộc chưa
    SELECT site, category,
           (array_agg(offer_count ORDER BY finished_at DESC) FILTER (WHERE status = 'success'))[1] AS offer_count,
           (array_agg(error ORDER BY finished_at DESC) FILTER (WHERE status = 'skipped'))[1] AS last_error,
           NOT bool_or(status = 'success') AND count(*) FILTER (WHERE status = 'skipped') >= 2 AS gave_up
    FROM raw._ingestion_log WHERE snapshot_date = %(d)s GROUP BY 1, 2
)
SELECT m.site, m.category, t.n, round(m.m)::int AS median_n, l.offer_count, l.last_error,
       coalesce(l.gave_up, false) AS gave_up
FROM med m
LEFT JOIN today t USING (site, category)
LEFT JOIN log l USING (site, category)
WHERE m.days >= %(min_days)s AND m.m >= %(min_median)s
ORDER BY 1, 2
"""


def _category_status(conn, day: date) -> list[dict]:
    """Mọi danh mục có lịch sử đủ dài, kèm số sản phẩm hôm nay, trung vị 7 ngày, số website công bố."""
    with conn.cursor() as cur:
        cur.execute(ANOMALY_SQL, {"d": day, "min_days": MIN_HISTORY_DAYS, "min_median": MIN_MEDIAN})
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


def is_anomaly(a: dict) -> bool:
    """Bất thường: hôm nay < 50% trung vị, hoặc chưa có dữ liệu và đã bỏ cuộc (lỗi 2 lần)."""
    if a["n"] is None:
        return a["gave_up"]
    return a["n"] < DROP_RATIO * a["median_n"]


def is_recovered(a: dict) -> bool:
    """Đã khôi phục: đủ ít nhất 90% trung vị (hoặc đủ số website công bố)."""
    if a["n"] is None:
        return False
    return a["n"] >= 0.9 * a["median_n"] or (a["offer_count"] and a["n"] >= a["offer_count"])


def find_anomalies(conn, day: date) -> list[dict]:
    return [a for a in _category_status(conn, day) if is_anomaly(a)]


def _rerun_hint(site: str, category: str) -> str:
    return (f'Chạy lại: Airflow → crawl_fnb → Trigger DAG w/ config '
            f'<code>{{"sites": ["{esc(site)}"], "categories": ["{esc(category)}"], "force": true}}</code>')


def _anomaly_line(a: dict) -> str:
    key = f"<b>{esc(a['site'])}</b>/{esc(a['category'])}"
    if a["n"] is None:
        return (f"• {key}: <b>0</b> sản phẩm (trung vị 7 ngày: {a['median_n']}). "
                f"Lỗi: {esc((a['last_error'] or '')[:160])}")
    line = (f"• {key}: <b>{a['n']}</b> sản phẩm, chỉ bằng {round(100 * a['n'] / a['median_n'])}% "
            f"trung vị 7 ngày ({a['median_n']}).")
    if a["offer_count"] and a["offer_count"] >= 0.8 * a["median_n"]:
        line += (f"\n  Website vẫn công bố {a['offer_count']} sản phẩm → lỗi ở bước tải trang "
                 f"(dừng sớm / tải chậm), không phải hết hàng.")
    return line


def alert_anomalies(conn, day: date) -> dict:
    """Gửi cảnh báo cho danh mục bất thường mới; gửi tin 'đã khôi phục' cho danh mục đã báo nay đủ dữ liệu.
    Mỗi danh mục: tối đa 1 cảnh báo + 1 tin khôi phục mỗi ngày."""
    status = _category_status(conn, day)
    new = [a for a in status if is_anomaly(a) and _claim(conn, day, "anomaly", f"{a['site']}/{a['category']}")]
    if new:
        lines = [f"🟠 <b>Số sản phẩm bất thường</b> – ngày {day:%d/%m/%Y}",
                 "Có thể website đổi cấu trúc trang, tải chậm hoặc chặn truy cập:"]
        lines += [_anomaly_line(a) for a in new]
        lines.append(_rerun_hint(new[0]["site"], new[0]["category"]))
        if send_telegram("\n".join(lines)):
            for a in new:
                _mark_sent(conn, day, "anomaly", f"{a['site']}/{a['category']}")

    # danh mục đã cảnh báo (gửi thành công) hôm nay mà giờ đủ dữ liệu -> báo khôi phục
    with conn.cursor() as cur:
        cur.execute("SELECT key FROM raw._alert_log WHERE alert_date = %s AND kind = 'anomaly' AND sent", (day,))
        alerted = {r[0] for r in cur.fetchall()}
    fixed = [a for a in status if f"{a['site']}/{a['category']}" in alerted and is_recovered(a)
             and _claim(conn, day, "recovered", f"{a['site']}/{a['category']}")]
    if fixed:
        lines = [f"✅ <b>Đã khôi phục</b> – ngày {day:%d/%m/%Y}"]
        for a in fixed:
            cov = f" ({round(100 * a['n'] / a['offer_count'])}% số website công bố)" if a["offer_count"] else ""
            lines.append(f"• <b>{esc(a['site'])}</b>/{esc(a['category'])}: {a['n']} sản phẩm{cov}")
        if send_telegram("\n".join(lines)):
            for a in fixed:
                _mark_sent(conn, day, "recovered", f"{a['site']}/{a['category']}")
    print(f"Ngày {day}: {len(new)} cảnh báo bất thường mới, {len(fixed)} danh mục đã khôi phục")
    return {"anomalies": len(new), "recovered": len(fixed)}


# --------------------------------------------------------------------------- 3. bản tin giá hằng ngày
DIGEST_HOUR = 9           # gửi khi mọi danh mục đã xong, hoặc từ 9h sáng dù chưa đủ (ghi rõ chỗ thiếu)
SITE_DROP_WARN = -15.0    # số sản phẩm giảm hơn 15% so với lần trước -> đánh dấu ⚠️

FROM_TODAY = """
    FROM marts.fct_price_daily f
    JOIN marts.dim_site s ON s.site = f.site
    JOIN marts.dim_product pr ON pr.product_key = f.product_key
    WHERE f.snapshot_date = %(d)s AND s.site_type = 'Siêu thị'
"""

# nguyên nhân thay đổi giá (theo trạng thái khuyến mãi so với lần trước)
CAUSE = {"bat_dau_khuyen_mai": "bắt đầu KM", "giam_sau_hon": "KM sâu hơn",
         "het_khuyen_mai": "hết KM", "giam_it_hon": "KM ít hơn"}


def num(x) -> str:
    """1234567 -> '1.234.567' (kiểu Việt Nam)."""
    return f"{int(x):,}".replace(",", ".")


def dec(x) -> str:
    """12.5 -> '12,5'."""
    return f"{float(x):.1f}".replace(".", ",")


def _configured_categories() -> dict[str, set[str]]:
    """{website: {mã danh mục}} theo categories.yaml – tổng số danh mục phải thu thập mỗi ngày."""
    import yaml

    with open(os.path.join(os.path.dirname(__file__), "categories.yaml"), encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    return {site: {c["code"] for c in cats} for site, cats in cfg.items()}


def digest_ready(conn, day: date, hour: int) -> tuple[bool, str]:
    """Đủ điều kiện gửi bản tin chưa: mọi danh mục đã xong (thành công / bỏ cuộc) hoặc đã tới DIGEST_HOUR."""
    from fnb.warehouse import categories_done

    need = {(s, c) for s, cats in _configured_categories().items() for c in cats}
    left = need - categories_done(conn, day)
    if not left:
        return True, "đủ mọi danh mục"
    if hour >= DIGEST_HOUR:
        return True, f"đã {DIGEST_HOUR}h, còn {len(left)} danh mục chưa xong"
    return False, f"còn {len(left)} danh mục chưa xong, chưa tới {DIGEST_HOUR}h"


def _rows(conn, sql: str, params: dict) -> list[tuple]:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def build_digest(conn, day: date) -> str | None:
    """Bản tin từ tầng marts (đã qua kiểm thử) cho ngày `day`. None nếu ngày đó chưa có dữ liệu siêu thị."""
    p = {"d": day}
    per_site = _rows(conn, f"""
        SELECT f.site, s.site_name, count(*),
               100.0 * count(*) FILTER (WHERE f.is_discounted) / count(*),
               count(*) FILTER (WHERE f.price_change_type = 'tang_gia'),
               count(*) FILTER (WHERE f.price_change_type = 'tang_gia' AND f.promo_change_type = 'het_khuyen_mai'),
               count(*) FILTER (WHERE f.price_change_type = 'giam_gia'),
               count(*) FILTER (WHERE f.price_change_type = 'giam_gia'
                                AND f.promo_change_type IN ('bat_dau_khuyen_mai', 'giam_sau_hon')),
               count(*) FILTER (WHERE f.promo_change_type = 'bat_dau_khuyen_mai')
        {FROM_TODAY} GROUP BY 1, 2 ORDER BY 3 DESC""", p)
    if not per_site:
        return None
    # số sản phẩm lần thu thập trước của từng siêu thị (để thấy dữ liệu có bị thiếu không)
    prev = dict(_rows(conn, """
        SELECT f.site, count(*) FROM marts.fct_price_daily f
        JOIN (SELECT site, max(snapshot_date) AS d FROM marts.fct_price_daily
              WHERE snapshot_date < %(d)s GROUP BY 1) l ON l.site = f.site AND l.d = f.snapshot_date
        GROUP BY 1""", p))
    ok_cats = dict(_rows(conn, """
        SELECT site, count(DISTINCT category) FROM raw._ingestion_log
        WHERE snapshot_date = %(d)s AND status = 'success' GROUP BY 1""", p))
    cfg = _configured_categories()
    promos = _rows(conn, f"""
        SELECT s.site_name, pr.product_name, f.price_vnd, f.list_price_vnd, f.discount_pct {FROM_TODAY}
          AND f.promo_change_type = 'bat_dau_khuyen_mai'
        ORDER BY f.discount_pct DESC, f.list_price_vnd DESC LIMIT 5""", p)
    drops = _rows(conn, f"""
        SELECT s.site_name, pr.product_name, f.prev_price_vnd, f.price_vnd, f.price_change_pct, f.promo_change_type
        {FROM_TODAY} AND f.price_change_type = 'giam_gia'
        ORDER BY f.price_change_pct ASC LIMIT 5""", p)

    lines = [f"📊 <b>Bản tin giá siêu thị – {day:%d/%m/%Y}</b>", ""]
    warn = False
    for site, name, n, pct, up, up_promo, down, down_promo, start in per_site:
        total_cats = len(cfg.get(site, ()))
        cats = ok_cats.get(site, 0)
        delta = (100.0 * (n - prev[site]) / prev[site]) if prev.get(site) else None
        flag = (cats < total_cats) or (delta is not None and delta < SITE_DROP_WARN)
        warn |= flag
        head = f"{'⚠️' if flag else '•'} <b>{esc(name)}</b>: {num(n)} SP"
        if delta is not None:
            head += f" ({'+' if delta >= 0 else ''}{dec(delta)}% so với lần trước)"
        head += f" · {cats}/{total_cats} danh mục"
        lines.append(head)
        lines.append(f"   đang giảm giá {dec(pct)}% · tăng giá {up} ({up_promo} do hết KM) · "
                     f"giảm giá {down} ({down_promo} do KM) · KM mới {start}")
    if warn:
        lines.append("<i>⚠️ = thiếu danh mục hoặc số sản phẩm giảm hơn 15% so với lần trước: có thể dữ liệu "
                     "chưa đủ, nên đối chiếu trước khi dùng.</i>")

    n_new = sum(r[8] for r in per_site)
    lines += ["", f"🏷 <b>Khuyến mãi mới sâu nhất</b> (tổng {n_new} sản phẩm bắt đầu KM)"]
    if not promos:
        lines.append("  – không có")
    for site, name, price, list_price, disc in promos:
        lines.append(f"  – {esc(name[:70])} ({esc(site)}): -{int(disc)}%, {num(list_price)}đ → {num(price)}đ")
    if drops:
        lines += ["", "📉 <b>Giảm giá mạnh nhất so với lần thu thập trước</b>"]
        for site, name, old, new, pct, promo in drops:
            cause = CAUSE.get(promo, "giá niêm yết giảm")
            lines.append(f"  – {esc(name[:70])} ({esc(site)}): {num(old)}đ → {num(new)}đ ({dec(pct)}%, {cause})")
    return "\n".join(lines)


def send_digest(conn, day: date, hour: int, force: bool = False) -> bool:
    """Gửi bản tin 1 lần/ngày, khi đủ điều kiện (digest_ready) và chưa gửi thành công."""
    ready, why = digest_ready(conn, day, hour)
    if not (ready or force):
        print(f"Chưa gửi bản tin ngày {day}: {why}")
        return False
    text = build_digest(conn, day)
    if text is None:
        print(f"Chưa có dữ liệu marts ngày {day} -> không gửi bản tin")
        return False
    if not _claim(conn, day, "digest", "daily"):
        print(f"Bản tin ngày {day} đã gửi thành công trước đó")
        return False
    print(f"Gửi bản tin ngày {day} ({why})")
    sent = send_telegram(text)
    if sent:
        _mark_sent(conn, day, "digest", "daily")
    return sent


if __name__ == "__main__":  # python -m fnb.alerts "nội dung thử"
    msg = " ".join(sys.argv[1:]) or "✅ Kết nối Telegram của hệ thống ELT giá F&amp;B hoạt động."
    print("Đã gửi" if send_telegram(msg) else "Không gửi được (xem thông báo phía trên)")

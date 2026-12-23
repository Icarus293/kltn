"""Cảnh báo qua Telegram: tác vụ lỗi, số sản phẩm bất thường (dấu hiệu website đổi cấu trúc), bản tin giá hằng ngày.

Cấu hình trong docker/.env (KHÔNG commit):
    TELEGRAM_BOT_TOKEN=123456:ABC...     # token do @BotFather cấp
    TELEGRAM_CHAT_ID=123456789           # id cuộc trò chuyện nhận tin (người dùng hoặc nhóm)
Thiếu một trong hai biến -> chỉ in nội dung ra log, không gửi (hệ thống vẫn chạy bình thường).

Mỗi cảnh báo bất thường / bản tin chỉ gửi 1 lần cho mỗi (ngày, loại, khóa) – ghi vào raw._alert_log – để lượt
chạy mỗi giờ không gửi lặp. Mỗi tin đã gửi được lưu mã (raw._telegram_message) để về sau SỬA / XÓA:
  - tin "tác vụ lỗi": tác vụ đó chạy lại thành công trong cùng lượt -> sửa thành "✅ Đã khắc phục"
  - tin "bất thường": danh mục đủ lại dữ liệu -> sửa dòng đó (và cả tin khi mọi danh mục đã khôi phục)
  - lượt chạy bị xóa khỏi Airflow -> xóa tin của lượt đó (Telegram chỉ cho bot xóa tin gửi trong 48 giờ; cũ hơn
    thì sửa thành "🗑 Lượt chạy đã được dọn")
Thử gửi tay trong container:  python -m fnb.alerts "Xin chào"
"""

from __future__ import annotations

import html
import json
import os
import sys
from datetime import date

import requests

API = "https://api.telegram.org/bot{token}/{method}"
MAX_LEN = 4000  # Telegram giới hạn 4096 ký tự / tin

# Ngưỡng phát hiện bất thường số lượng
MIN_MEDIAN = 20       # chỉ xét danh mục có trung vị 7 ngày từ 20 sản phẩm trở lên
DROP_RATIO = 0.5      # hôm nay < 50% trung vị -> bất thường
MIN_HISTORY_DAYS = 2  # cần ít nhất 2 ngày lịch sử

ALERT_LOG_DDL = """
CREATE TABLE IF NOT EXISTS raw._alert_log (
    alert_date  date        NOT NULL,
    kind        text        NOT NULL,   -- anomaly | digest
    key         text        NOT NULL,   -- vd. site/category
    sent        boolean     NOT NULL,   -- false = chưa cấu hình Telegram, chỉ ghi log
    created_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (alert_date, kind, key)
);
"""

MESSAGE_DDL = """
CREATE TABLE IF NOT EXISTS raw._telegram_message (
    chat_id     bigint      NOT NULL,
    message_id  bigint      NOT NULL,
    kind        text        NOT NULL,   -- task_failed | anomaly | digest
    dag_id      text,
    run_id      text,
    task_id     text,
    map_index   integer,
    alert_date  date,
    payload     jsonb,                  -- anomaly: {"keys": [...], "header": ..., "lines": {...}, "hint": ...}
    text        text        NOT NULL,   -- nội dung hiện tại của tin
    status      text        NOT NULL DEFAULT 'active',   -- active | resolved | deleted | cleaned
    sent_at     timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz,
    PRIMARY KEY (chat_id, message_id)
);
"""


def esc(s) -> str:
    return html.escape(str(s), quote=False)


# --------------------------------------------------------------------------- 0. Telegram API + lưu mã tin
def _tg(method: str, **params) -> tuple[bool, object]:
    """Gọi Bot API. Trả (ok, result | mô tả lỗi). Không ném lỗi, không in URL (chứa token)."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        return False, "chưa cấu hình TELEGRAM_BOT_TOKEN"
    try:
        r = requests.post(API.format(token=token, method=method), json=params, timeout=20)
        data = r.json()
    except (requests.RequestException, ValueError) as exc:
        return False, type(exc).__name__
    return (True, data["result"]) if data.get("ok") else (False, data.get("description", ""))


def send_telegram(text: str) -> list[tuple[int, int]]:
    """Gửi một tin (HTML). Trả danh sách (chat_id, message_id) đã gửi – rỗng nếu không gửi được."""
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not os.environ.get("TELEGRAM_BOT_TOKEN") or not chat_id:
        print("[CẢNH BÁO – chưa cấu hình Telegram, chỉ in ra log]\n" + text)
        return []
    sent = []
    for i in range(0, len(text), MAX_LEN):
        ok, res = _tg("sendMessage", chat_id=chat_id, text=text[i:i + MAX_LEN], parse_mode="HTML",
                      disable_web_page_preview=True)
        if not ok:
            print(f"Không gửi được Telegram: {res}")
            return []
        sent.append((res["chat"]["id"], res["message_id"]))
    return sent


def edit_message(chat_id: int, message_id: int, text: str) -> bool:
    ok, res = _tg("editMessageText", chat_id=chat_id, message_id=message_id, text=text[:MAX_LEN],
                  parse_mode="HTML", disable_web_page_preview=True)
    return ok or "message is not modified" in str(res)


def delete_message(chat_id: int, message_id: int) -> bool:
    """Xóa tin của bot. Telegram chỉ cho xóa tin gửi trong vòng 48 giờ -> False nếu không xóa được."""
    ok, res = _tg("deleteMessage", chat_id=chat_id, message_id=message_id)
    return ok or "message to delete not found" in str(res)


def record_messages(conn, sent: list[tuple[int, int]], kind: str, text: str, *, dag_id=None, run_id=None,
                    task_id=None, map_index=None, alert_date=None, payload=None) -> None:
    """Lưu mã các tin vừa gửi để về sau sửa / xóa."""
    if not sent:
        return
    with conn.cursor() as cur:
        cur.execute(MESSAGE_DDL)
        for chat_id, message_id in sent:
            cur.execute("""INSERT INTO raw._telegram_message (chat_id, message_id, kind, dag_id, run_id, task_id,
                               map_index, alert_date, payload, text) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                           ON CONFLICT DO NOTHING""",
                        (chat_id, message_id, kind, dag_id, run_id, task_id, map_index, alert_date,
                         json.dumps(payload, ensure_ascii=False) if payload is not None else None, text))
    conn.commit()


def _set_message(conn, chat_id: int, message_id: int, status: str, text: str | None = None,
                 payload: dict | None = None) -> None:
    with conn.cursor() as cur:
        cur.execute("""UPDATE raw._telegram_message SET status = %s, text = coalesce(%s, text),
                           payload = coalesce(%s::jsonb, payload), updated_at = now()
                       WHERE chat_id = %s AND message_id = %s""",
                    (status, text, json.dumps(payload, ensure_ascii=False) if payload is not None else None,
                     chat_id, message_id))
    conn.commit()


def _warehouse_conn():
    from airflow.providers.postgres.hooks.postgres import PostgresHook

    return PostgresHook(postgres_conn_id="postgres_warehouse").get_conn()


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
FAIL_HEADER = "🔴 <b>Tác vụ lỗi</b>"


def _task_label(ti) -> str:
    return ti.task_id + (f"[{ti.map_index}]" if getattr(ti, "map_index", -1) >= 0 else "")


def task_failure_alert(context) -> None:
    """on_failure_callback của Airflow: gọi khi tác vụ lỗi sau khi đã hết số lần thử lại."""
    ti = context.get("task_instance")
    exc = context.get("exception")
    text = (f"{FAIL_HEADER}\n"
            f"DAG: <code>{esc(ti.dag_id)}</code>\n"
            f"Tác vụ: <code>{esc(_task_label(ti))}</code> (lần thử {ti.try_number})\n"
            f"Lượt: <code>{esc(context.get('run_id'))}</code>\n"
            f"Lỗi: {esc(str(exc)[:600]) if exc else '(xem log)'}")
    log_url = getattr(ti, "log_url", None)
    if log_url:
        text += f'\n<a href="{esc(log_url)}">Mở log trên Airflow</a>'
    sent = send_telegram(text)
    try:
        with _warehouse_conn() as conn:
            record_messages(conn, sent, "task_failed", text, dag_id=ti.dag_id, run_id=context.get("run_id"),
                            task_id=ti.task_id, map_index=getattr(ti, "map_index", -1))
    except Exception as e:   # không để lỗi lưu mã tin làm hỏng callback
        print(f"Không lưu được mã tin Telegram: {type(e).__name__}: {e}")


def task_success_resolve(context) -> None:
    """on_success_callback: tác vụ từng bị báo lỗi (cùng lượt, cùng map_index) nay chạy lại thành công
    -> sửa tin cũ thành "✅ Đã khắc phục" (giữ lại để còn biết từng có sự cố)."""
    from datetime import datetime

    ti = context.get("task_instance")
    try:
        with _warehouse_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT to_regclass('raw._telegram_message') IS NOT NULL")
                if not cur.fetchone()[0]:
                    return
                cur.execute("""SELECT chat_id, message_id, text FROM raw._telegram_message
                               WHERE kind = 'task_failed' AND status = 'active' AND dag_id = %s AND run_id = %s
                                 AND task_id = %s AND map_index = %s""",
                            (ti.dag_id, context.get("run_id"), ti.task_id, getattr(ti, "map_index", -1)))
                rows = cur.fetchall()
            for chat_id, message_id, text in rows:
                new = text.replace(FAIL_HEADER, f"✅ <b>Đã khắc phục</b> – chạy lại thành công lúc "
                                                f"{datetime.now():%H:%M %d/%m}", 1)
                if edit_message(chat_id, message_id, new):
                    _set_message(conn, chat_id, message_id, "resolved", new)
                    print(f"Đã sửa tin Telegram {message_id} thành 'đã khắc phục'")
    except Exception as e:
        print(f"Không cập nhật được tin Telegram: {type(e).__name__}: {e}")


def sync_run_messages(conn) -> dict:
    """Tin gắn với một lượt chạy đã bị xóa khỏi Airflow (xóa tay trên giao diện / DAG dọn dẹp) -> xóa tin;
    tin quá 48 giờ (Telegram không cho xóa) -> sửa thành "🗑 Lượt chạy đã được dọn"."""
    from airflow.models import DagRun
    from airflow.utils.session import create_session

    with conn.cursor() as cur:
        cur.execute("SELECT to_regclass('raw._telegram_message') IS NOT NULL")
        if not cur.fetchone()[0]:
            return {"deleted": 0, "cleaned": 0}
        cur.execute("""SELECT chat_id, message_id, dag_id, run_id FROM raw._telegram_message
                       WHERE run_id IS NOT NULL AND status IN ('active', 'resolved')""")
        rows = cur.fetchall()
    if not rows:
        return {"deleted": 0, "cleaned": 0}
    dags = {r[2] for r in rows}
    with create_session() as s:
        existing = set(s.query(DagRun.dag_id, DagRun.run_id).filter(DagRun.dag_id.in_(dags)).all())
    out = {"deleted": 0, "cleaned": 0}
    for chat_id, message_id, dag_id, run_id in rows:
        if (dag_id, run_id) in existing:
            continue
        if delete_message(chat_id, message_id):
            _set_message(conn, chat_id, message_id, "deleted")
            out["deleted"] += 1
        elif edit_message(chat_id, message_id, f"🗑 <i>Lượt chạy <code>{esc(run_id)}</code> của "
                                               f"<code>{esc(dag_id)}</code> đã được dọn khỏi Airflow – thông báo "
                                               f"này không còn hiệu lực.</i>"):
            _set_message(conn, chat_id, message_id, "cleaned")
            out["cleaned"] += 1
    print(f"Tin Telegram của lượt chạy đã xóa: {out}")
    return out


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
           -- bỏ cuộc thật: lỗi >= 2 lần, không tính lỗi tạm thời RobotsUnavailable / NetworkUnavailable (mất mạng) – trường hợp đó
           -- đã có cảnh báo "tác vụ lỗi" và lượt sau tự thử lại
           NOT bool_or(status = 'success')
             AND count(*) FILTER (WHERE status = 'skipped'
                                  AND coalesce(error, '') NOT LIKE '%%RobotsUnavailable%%'
                                  AND coalesce(error, '') NOT LIKE '%%NetworkUnavailable%%') >= 2 AS gave_up,
           -- mới cào thiếu 1 lần, lượt sau sẽ tự cào lại -> chưa cảnh báo
           NOT bool_or(status = 'success' AND NOT partial)
             AND count(*) FILTER (WHERE status = 'success' AND partial) = 1 AS retry_pending
    FROM raw._ingestion_log WHERE snapshot_date = %(d)s GROUP BY 1, 2
)
SELECT m.site, m.category, t.n, round(m.m)::int AS median_n, l.offer_count, l.last_error,
       coalesce(l.gave_up, false) AS gave_up, coalesce(l.retry_pending, false) AS retry_pending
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
    if a.get("retry_pending"):
        return False
    return a["n"] < DROP_RATIO * a["median_n"]


def is_recovered(a: dict) -> bool:
    """Đã khôi phục: đủ ít nhất 90% trung vị (hoặc đủ số website công bố)."""
    if a["n"] is None:
        return False
    return a["n"] >= 0.9 * a["median_n"] or bool(a["offer_count"] and a["n"] >= a["offer_count"])


def find_anomalies(conn, day: date) -> list[dict]:
    return [a for a in _category_status(conn, day) if is_anomaly(a)]


def _rerun_hint(site: str, category: str) -> str:
    return (f'Chạy lại: Airflow → crawl_fnb → Trigger DAG w/ config '
            f'<code>{{"sites": ["{esc(site)}"], "categories": ["{esc(category)}"], "force": true}}</code>')


def short_error(err: str | None) -> str:
    """Lỗi kỹ thuật dài (kèm stacktrace Chrome) -> một cụm ngắn dễ hiểu cho tin nhắn."""
    e = err or ""
    if "NetworkUnavailable" in e or "net::ERR_" in e:
        return "mất mạng"
    if "RobotsUnavailable" in e:
        return "không tải được robots.txt (mất mạng?)"
    if "DisallowedByRobots" in e:
        return "robots.txt cấm đường dẫn"
    if "không thấy sản phẩm" in e:
        return "không thấy sản phẩm trên trang"
    if "script timeout" in e or "Timed out receiving message" in e or "TimeoutException" in e:
        return "trang tải quá lâu"
    if "không tách được" in e:
        return "không tách được sản phẩm (web đổi cấu trúc?)"
    first = e.split("\n")[0].replace("RuntimeError: cào lỗi: ", "").replace("Message: ", "")
    return first[:100] or "không rõ"


GROUP_MIN = 3   # >= 3 danh mục cùng website, cùng lỗi, cùng 0 sản phẩm -> gộp thành 1 dòng


def _anomaly_line(a: dict) -> str:
    key = f"<b>{esc(a['site'])}</b>/{esc(a['category'])}"
    if a["n"] is None:
        return (f"• {key}: <b>0</b> sản phẩm (trung vị 7 ngày: {a['median_n']}) – "
                f"{esc(short_error(a['last_error']))}")
    line = (f"• {key}: <b>{a['n']}</b> sản phẩm, chỉ bằng {round(100 * a['n'] / a['median_n'])}% "
            f"trung vị 7 ngày ({a['median_n']}).")
    if a["offer_count"] and a["offer_count"] >= 0.8 * a["median_n"]:
        line += (f"\n  Website vẫn công bố {a['offer_count']} sản phẩm → lỗi ở bước tải trang "
                 f"(dừng sớm / tải chậm), không phải hết hàng.")
    return line


def _recovered_line(a: dict) -> str:
    cov = f", {round(100 * a['n'] / a['offer_count'])}% số website công bố" if a["offer_count"] else ""
    return f"• ✅ <b>{esc(a['site'])}</b>/{esc(a['category'])}: đã đủ lại {a['n']} sản phẩm{cov}"


def _group_anomalies(new: list[dict]) -> list[dict]:
    """Gộp các danh mục cùng website + cùng lỗi + 0 sản phẩm thành một dòng (tránh tin dài hàng chục dòng)."""
    buckets: dict[tuple, list[dict]] = {}
    for a in new:
        k = (a["site"], short_error(a["last_error"])) if a["n"] is None else (a["site"], a["category"], "drop")
        buckets.setdefault(k, []).append(a)
    groups = []
    for k, items in buckets.items():
        keys = [f"{a['site']}/{a['category']}" for a in items]
        if len(items) >= GROUP_MIN:
            cats = ", ".join(a["category"] for a in items[:4]) + (", …" if len(items) > 4 else "")
            line = (f"• <b>{esc(k[0])}</b>: <b>{len(items)} danh mục</b> 0 sản phẩm – {esc(k[1])}\n"
                    f"  ({esc(cats)})")
        else:
            line = "\n".join(_anomaly_line(a) for a in items)
        groups.append({"keys": keys, "line": line, "ok": None})
    return groups


def _groups_of(p: dict) -> list[dict]:
    """Payload cũ (mỗi danh mục một dòng: keys/lines/recovered) -> dạng nhóm."""
    if "groups" in p:
        return p["groups"]
    p["groups"] = [{"keys": [k], "line": p["lines"][k], "ok": p.get("recovered", {}).get(k)} for k in p["keys"]]
    return p["groups"]


def _rerun_hint_groups(groups: list[dict]) -> str:
    keys = [k for g in groups for k in g["keys"]]
    if len(keys) == 1:
        site, cat = keys[0].split("/", 1)
        return _rerun_hint(site, cat)
    sites = sorted({k.split("/", 1)[0] for k in keys})
    sites_json = ", ".join(f'"{esc(s)}"' for s in sites)
    return (f"Chạy lại cả website: Airflow → crawl_fnb → Trigger DAG w/ config "
            f'<code>{{"sites": [{sites_json}], "force": true}}</code>')


def _anomaly_text(day: date, p: dict, fixed: set[str]) -> str:
    """Nội dung tin bất thường theo trạng thái hiện tại: nhóm đã khôi phục ghi ✅; tất cả đã khôi phục thì đổi tiêu đề."""
    groups = _groups_of(p)
    done = set(p["keys"]) <= fixed
    head = (f"✅ <b>Đã khôi phục</b> – cảnh báo số sản phẩm bất thường ngày {day:%d/%m/%Y}" if done
            else f"🟠 <b>Số sản phẩm bất thường</b> – ngày {day:%d/%m/%Y}")
    lines = [head] + ([] if done else ["Có thể website đổi cấu trúc trang, tải chậm hoặc chặn truy cập:"])
    lines += [g["ok"] if g["ok"] and set(g["keys"]) <= fixed else g["line"] for g in groups]
    if not done:
        lines.append(p["hint"])
    return "\n".join(lines)


def alert_anomalies(conn, day: date) -> dict:
    """Gửi cảnh báo cho danh mục bất thường mới; danh mục đã báo mà nay đủ dữ liệu -> SỬA tin cũ (ghi ✅),
    không gửi thêm tin mới. Mỗi danh mục: tối đa 1 cảnh báo mỗi ngày."""
    status = _category_status(conn, day)
    by_key = {f"{a['site']}/{a['category']}": a for a in status}
    new = [a for a in status if is_anomaly(a) and _claim(conn, day, "anomaly", f"{a['site']}/{a['category']}")]
    if new:
        keys = [f"{a['site']}/{a['category']}" for a in new]
        groups = _group_anomalies(new)
        payload = {"keys": keys, "groups": groups, "hint": _rerun_hint_groups(groups)}
        text = _anomaly_text(day, payload, set())
        sent = send_telegram(text)
        if sent:
            for k in keys:
                _mark_sent(conn, day, "anomaly", k)
            record_messages(conn, sent, "anomaly", text, alert_date=day, payload=payload)

    # tin bất thường còn hiệu lực hôm nay: danh mục nào đã đủ lại thì sửa dòng đó
    fixed_n = 0
    with conn.cursor() as cur:
        cur.execute("SELECT to_regclass('raw._telegram_message') IS NOT NULL")
        has_table = cur.fetchone()[0]
        rows = []
        if has_table:
            cur.execute("""SELECT chat_id, message_id, payload, text FROM raw._telegram_message
                           WHERE kind = 'anomaly' AND status = 'active' AND alert_date = %s""", (day,))
            rows = cur.fetchall()
    for chat_id, message_id, payload, old_text in rows:
        fixed = {k for k in payload["keys"] if k in by_key and is_recovered(by_key[k])}
        for g in _groups_of(payload):
            if not g["ok"] and set(g["keys"]) <= fixed:
                g["ok"] = (_recovered_line(by_key[g["keys"][0]]) if len(g["keys"]) == 1 else
                           f"• ✅ <b>{esc(g['keys'][0].split('/', 1)[0])}</b>: {len(g['keys'])} danh mục đã đủ lại dữ liệu")
        text = _anomaly_text(day, payload, fixed)
        if text != old_text and edit_message(chat_id, message_id, text):
            all_done = set(payload["keys"]) <= fixed
            _set_message(conn, chat_id, message_id, "resolved" if all_done else "active", text, payload)
            fixed_n += len(fixed)
    print(f"Ngày {day}: {len(new)} cảnh báo bất thường mới, cập nhật khôi phục cho {fixed_n} danh mục")
    return {"anomalies": len(new), "recovered": fixed_n}


# --------------------------------------------------------------------------- 2b. website có thể đã đổi giao diện
PHOTO_CAPTION_MAX = 1024   # Telegram giới hạn chú thích ảnh 1.024 ký tự


def send_photo(png: bytes, caption: str) -> list[tuple[int, int]]:
    """Gửi một ảnh kèm chú thích (HTML). Rỗng nếu chưa cấu hình / gửi lỗi."""
    token, chat_id = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        print("[CẢNH BÁO – chưa cấu hình Telegram, chỉ in ra log]\n" + caption)
        return []
    try:
        r = requests.post(API.format(token=token, method="sendPhoto"), timeout=30,
                          data={"chat_id": chat_id, "caption": caption[:PHOTO_CAPTION_MAX], "parse_mode": "HTML"},
                          files={"photo": ("trang.png", png, "image/png")})
        data = r.json()
    except (requests.RequestException, ValueError) as exc:
        print(f"Không gửi được ảnh Telegram: {type(exc).__name__}")
        return []
    if not data.get("ok"):
        print(f"Không gửi được ảnh Telegram: {data.get('description', '')}")
        return []
    return [(data["result"]["chat"]["id"], data["result"]["message_id"])]


def alert_layout(site: str, day: date, run_id: str | None, *, stopped: bool, categories: list[str],
                 error: str | None = None, debug_dir: str | None = None, png: bytes | None = None) -> bool:
    """Cảnh báo NGAY trong lúc cào (không đợi check_anomalies), tối đa 1 lần / website / ngày:
    - stopped=True : nhiều danh mục liền "không thấy sản phẩm" -> đã dừng website này trong lượt (bước B);
    - stopped=False: không thấy thẻ quen nhưng vẫn có link sản phẩm -> chế độ dự phòng, HTML đã lưu (bước A).
    Kèm ảnh chụp trang nếu có. Trả True nếu đã gửi."""
    try:
        with _warehouse_conn() as conn:
            if not _claim(conn, day, "layout", site):
                return False
            if stopped:
                text = (f"⚠️ <b>{esc(site)}: có thể đã đổi giao diện</b>\n"
                        f"{len(categories)} danh mục liền không thấy sản phẩm ({esc(', '.join(categories))}) – "
                        f"website đổi giao diện, đang lỗi, chặn truy cập hoặc tải quá chậm.\n"
                        f"Đã <b>dừng website này</b> trong lượt <code>{esc(run_id)}</code>; các danh mục còn lại để "
                        f"lượt sau. Các website khác vẫn chạy bình thường.\n"
                        f"Lỗi: {esc(short_error(error))}")
            else:
                text = (f"⚠️ <b>{esc(site)}: có thể đã đổi giao diện</b>\n"
                        f"Không thấy thẻ sản phẩm quen thuộc nhưng trang vẫn có link sản phẩm → đã chuyển sang "
                        f"<b>chế độ dự phòng</b>: vẫn tải đủ trang và <b>lưu HTML</b> ({esc(', '.join(categories))}).\n"
                        f"Cách xử lý: sửa hàm parse trong <code>plugins/fnb/{esc(site)}.py</code>, khởi động lại "
                        f"scheduler, rồi Clear <code>parse_load_site</code> (+ Downstream) của lượt "
                        f"<code>{esc(run_id)}</code> – <b>không cần cào lại</b>.")
            if debug_dir:
                text += f"\nẢnh + HTML trang lỗi: <code>{esc(debug_dir.replace('/opt/airflow/', ''))}</code>"
            sent = send_photo(png, text) if png else []
            if not sent:   # không có ảnh hoặc gửi ảnh lỗi -> gửi tin chữ
                sent = send_telegram(text)
            if sent:
                _mark_sent(conn, day, "layout", site)
                record_messages(conn, sent, "layout", text, dag_id="crawl_fnb", run_id=run_id, alert_date=day,
                                payload={"site": site, "stopped": stopped, "categories": categories})
            return bool(sent)
    except Exception as e:   # cảnh báo lỗi không được làm hỏng việc cào
        print(f"Không gửi được cảnh báo giao diện: {type(e).__name__}: {e}")
        return False


# --------------------------------------------------------------------------- 2b. độ mới của nguồn (dbt source freshness)
FRESHNESS_HEADER = "⏰ <b>Dữ liệu chưa được cập nhật</b>"


def freshness_problems(sources_json: dict) -> list[dict]:
    """Từ target/sources.json của `dbt source freshness` -> các nguồn vượt ngưỡng (warn / error / lỗi khi chạy).

    Ngưỡng khai báo ở dbt/models/staging/_sources.yml (warn 30 giờ, error 72 giờ, tính trên max(_loaded_at)):
    phát hiện TOÀN BỘ luồng ngừng nạp (máy tắt lâu, mọi website lỗi); thiếu từng danh mục do check_anomalies lo."""
    out = []
    for r in sources_json.get("results", []):
        status = r.get("status")
        if status in (None, "pass"):
            continue
        crit = r.get("criteria") or {}
        age = r.get("max_loaded_at_time_ago_in_s")
        out.append({
            "source": r.get("unique_id", "?").split(".", 2)[-1],          # raw.fnb_product_snapshot
            "status": status,                                               # warn | error | runtime error
            "hours": round(age / 3600, 1) if age is not None else None,
            "max_loaded_at": r.get("max_loaded_at"),
            "warn_h": (crit.get("warn_after") or {}).get("count"),
            "error_h": (crit.get("error_after") or {}).get("count"),
            "message": r.get("message") or r.get("error"),
        })
    return out


def freshness_text(problems: list[dict]) -> str:
    lines = [FRESHNESS_HEADER]
    for p in problems:
        if p["hours"] is None:
            lines.append(f"• <code>{esc(p['source'])}</code>: không kiểm tra được ({esc(p['status'])}"
                         f"{': ' + esc(str(p['message'])[:200]) if p['message'] else ''})")
            continue
        level = "🔴 quá ngưỡng lỗi" if p["status"] == "error" else "🟠 quá ngưỡng cảnh báo"
        lines.append(f"• <code>{esc(p['source'])}</code>: lần nạp mới nhất cách đây <b>{dec(p['hours'])} giờ</b> "
                     f"({level}; ngưỡng {p['warn_h']} giờ / {p['error_h']} giờ)")
    lines.append("<i>Giá trên website chỉ là giá hiện tại: khoảng thời gian không nạp được sẽ không lấy bù được.</i>")
    return "\n".join(lines)


def alert_freshness(conn, day: date, sources_json: dict) -> dict:
    """Gửi tối đa 1 tin mỗi ngày cho mỗi mức (warn / error); lượt mỗi giờ không gửi lặp."""
    problems = freshness_problems(sources_json)
    sent_levels = []
    for level in sorted({p["status"] for p in problems}):
        group = [p for p in problems if p["status"] == level]
        if not _claim(conn, day, "freshness", level):
            continue
        text = freshness_text(group)
        sent = send_telegram(text)
        if sent:
            _mark_sent(conn, day, "freshness", level)
            record_messages(conn, sent, "freshness", text, alert_date=day, payload={"problems": group})
            sent_levels.append(level)
    return {"problems": problems, "sent": sent_levels}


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
    """Bản tin cho ngày `day`. Số liệu giá đọc từ bản marts ĐÃ CÔNG BỐ (DuckDB, chỉ thay khi dbt_test đạt – xem
    fnb/marts_db.py); `conn` (PostgreSQL) chỉ dùng cho nhật ký thu thập raw._ingestion_log.
    None nếu bản đã công bố chưa có dữ liệu siêu thị ngày đó (vd. dbt_test của ngày đó lỗi -> không gửi)."""
    from fnb.marts_db import rows as marts_rows

    p = {"d": day}
    per_site = marts_rows(f"""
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
    prev = dict(marts_rows("""
        SELECT f.site, count(*) FROM marts.fct_price_daily f
        JOIN (SELECT site, max(snapshot_date) AS d FROM marts.fct_price_daily
              WHERE snapshot_date < %(d)s GROUP BY 1) l ON l.site = f.site AND l.d = f.snapshot_date
        GROUP BY 1""", p))
    ok_cats = dict(_rows(conn, """
        SELECT site, count(DISTINCT category) FROM raw._ingestion_log
        WHERE snapshot_date = %(d)s AND status = 'success' GROUP BY 1""", p))
    cfg = _configured_categories()
    promos = marts_rows(f"""
        SELECT s.site_name, pr.product_name, f.price_vnd, f.list_price_vnd, f.discount_pct {FROM_TODAY}
          AND f.promo_change_type = 'bat_dau_khuyen_mai'
        ORDER BY f.discount_pct DESC, f.list_price_vnd DESC LIMIT 5""", p)
    drops = marts_rows(f"""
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
        record_messages(conn, sent, "digest", text, alert_date=day)
    return bool(sent)


if __name__ == "__main__":  # python -m fnb.alerts "nội dung thử"
    msg = " ".join(sys.argv[1:]) or "✅ Kết nối Telegram của hệ thống ELT giá F&amp;B hoạt động."
    print("Đã gửi" if send_telegram(msg) else "Không gửi được (xem thông báo phía trên)")

"""Bot Telegram tương tác: trả lời lệnh /start, /help, /status, /bantin, /gia.

Chạy thành container riêng (docker-compose: telegram-bot), hỏi Telegram liên tục bằng long polling – không cần
mở cổng mạng. Chỉ trả lời các chat id trong TELEGRAM_ALLOWED_CHAT_IDS (mặc định = TELEGRAM_CHAT_ID).
Khi khởi động, bot tự đặt lời giới thiệu ("What can this bot do?"), mô tả ngắn và menu lệnh.

Chạy tay:  cd /opt/airflow/plugins && python -m fnb.telegram_bot
"""

from __future__ import annotations

import json
import os
import random
import re
import time
import traceback
from datetime import date, datetime
from pathlib import Path

import psycopg2
import requests

from fnb.alerts import _configured_categories, build_digest, dec, esc, num
from fnb.marts_db import rows as marts_rows   # dữ liệu giá: bản marts đã qua kiểm thử (DuckDB)

API = "https://api.telegram.org/bot{token}/{method}"
MAX_AGE_SECONDS = 120   # bỏ qua tin nhắn cũ hơn 2 phút (vd. tin gửi lúc bot đang tắt)

DESCRIPTION = (
    "🛒 Bot của hệ thống ELT theo dõi giá trên kênh TMĐT của 5 siêu thị (Bách Hóa Xanh, Co.op Online, "
    "Lotte Mart, Kingfoodmart, Siêu thị GO!) và 3 chuỗi F&B.\n\n"
    "Tự động gửi:\n"
    "🔴 tác vụ thu thập / biến đổi bị lỗi\n"
    "🟠 số sản phẩm bất thường (website đổi cấu trúc, tải thiếu)\n"
    "✅ sự cố đã khôi phục\n"
    "📊 bản tin giá mỗi ngày\n\n"
    "Lệnh: /status tình trạng hôm nay · /bantin bản tin mới nhất · /gia <tên> so giá một sản phẩm · /link link dashboard · /help"
)
SHORT_DESCRIPTION = "Cảnh báo & bản tin giá 5 siêu thị, 3 chuỗi F&B – đồ án ELT (Airflow, dbt)."
COMMANDS = [
    ("status", "Tình trạng thu thập hôm nay"),
    ("bantin", "Bản tin giá mới nhất"),
    ("gia", "So giá một sản phẩm, vd. /gia sữa tươi vinamilk"),
    ("link", "Link công khai của dashboard và Airflow"),
    ("help", "Hướng dẫn và ý nghĩa các thông báo"),
]

HELP = """🤖 <b>Bot giá thực phẩm &amp; đồ uống</b>
Bot gắn với hệ thống ELT tự động thu thập giá công khai trên kênh TMĐT của 5 siêu thị và 3 chuỗi F&amp;B mỗi ngày.

<b>Lệnh</b>
/status – tiến độ thu thập hôm nay của từng website, lượt chạy và kiểm thử gần nhất
/bantin – bản tin giá của ngày gần nhất có dữ liệu
/gia &lt;tên sản phẩm&gt; – tìm sản phẩm ở mọi siêu thị, so đơn giá (đ/kg, đ/lít…). Gõ có dấu hoặc không dấu đều được.
   Ví dụ: <code>/gia sữa tươi vinamilk 1 lít</code>, <code>/gia nuoc mam nam ngu</code>
/link – link công khai (Cloudflare) của dashboard và Airflow; link đổi khi khởi động lại, bot tự gửi link mới

<b>Thông báo tự động</b>
🔴 <b>Tác vụ lỗi</b> – một bước trong Airflow lỗi sau khi đã tự thử lại → mở log xem nguyên nhân
🟠 <b>Số sản phẩm bất thường</b> – danh mục còn dưới 50% so với trung vị 7 ngày, hoặc lỗi 2 lần → chạy lại danh mục
✅ <b>Đã khôi phục</b> – danh mục từng bị báo nay đã đủ dữ liệu
📊 <b>Bản tin giá</b> – mỗi ngày 1 lần, khi đủ danh mục hoặc từ 9h sáng. Dòng có ⚠️ = dữ liệu siêu thị đó có thể chưa đủ

Dữ liệu chỉ gồm thông tin công khai; hệ thống tuân thủ robots.txt, không đăng nhập, không vượt CAPTCHA."""


# --------------------------------------------------------------------------- Telegram API
def _token() -> str:
    return os.environ["TELEGRAM_BOT_TOKEN"]


def call(method: str, http_timeout: int = 30, **params):
    try:
        r = requests.post(API.format(token=_token(), method=method), json=params, timeout=http_timeout)
    except requests.RequestException as exc:   # thông báo lỗi của requests chứa cả URL (có token) -> che đi
        raise RuntimeError(f"{method}: {type(exc).__name__}: {str(exc).replace(_token(), '***')[:300]}") from None
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(f"{method}: {data.get('description')}")   # không in URL (chứa token)
    return data["result"]


def reply(chat_id: int, text: str) -> None:
    for i in range(0, len(text), 4000):
        call("sendMessage", chat_id=chat_id, text=text[i:i + 4000], parse_mode="HTML",
             disable_web_page_preview=True)


def setup_profile() -> None:
    """Mức 1: lời giới thiệu, mô tả ngắn, menu lệnh (Telegram lưu lại, kể cả khi bot tắt)."""
    call("setMyDescription", description=DESCRIPTION)
    call("setMyShortDescription", short_description=SHORT_DESCRIPTION)
    call("setMyCommands", commands=[{"command": c, "description": d} for c, d in COMMANDS])
    print("Đã đặt lời giới thiệu, mô tả ngắn và menu lệnh")


def allowed_chats() -> set[int]:
    raw = os.environ.get("TELEGRAM_ALLOWED_CHAT_IDS") or os.environ.get("TELEGRAM_CHAT_ID") or ""
    return {int(x) for x in re.split(r"[,\s]+", raw) if x.strip()}


# --------------------------------------------------------------------------- dữ liệu
def warehouse():
    return psycopg2.connect(os.environ["AIRFLOW_CONN_POSTGRES_WAREHOUSE"])


def airflow_db():
    return psycopg2.connect(os.environ["AIRFLOW__DATABASE__SQL_ALCHEMY_CONN"].replace("+psycopg2", ""))


def rows(conn, sql: str, params=None) -> list[tuple]:
    with conn.cursor() as cur:
        cur.execute(sql, params or {})
        return cur.fetchall()


SITE_NAMES = {"bachhoaxanh": "Bách Hóa Xanh", "lottemart": "Lotte Mart", "cooponline": "Co.op Online",
              "kingfoodmart": "Kingfoodmart", "sieuthigo": "Siêu thị GO!", "lotteria": "Lotteria",
              "dominos": "Domino's Pizza", "thecoffeehouse": "The Coffee House"}


def fmt_time(t: datetime | None) -> str:
    return t.astimezone().strftime("%H:%M %d/%m") if t else "–"


# --------------------------------------------------------------------------- /status
def cmd_status(_args: str) -> str:
    today = date.today()
    cfg = _configured_categories()
    with warehouse() as conn:
        log = {r[0]: r[1:] for r in rows(conn, """
            SELECT site,
                   count(DISTINCT category) FILTER (WHERE status = 'success'),
                   count(DISTINCT category) FILTER (WHERE status = 'skipped'),
                   max(finished_at)
            FROM raw._ingestion_log WHERE snapshot_date = %(d)s GROUP BY 1""", {"d": today})}
        n_rows = dict(rows(conn, """SELECT site, count(*) FROM raw.fnb_product_snapshot
                                    WHERE snapshot_date = %(d)s GROUP BY 1""", {"d": today}))
        alerts = rows(conn, """SELECT kind, count(*) FROM raw._alert_log
                               WHERE alert_date = %(d)s AND sent GROUP BY 1 ORDER BY 1""", {"d": today}) \
            if rows(conn, "SELECT to_regclass('raw._alert_log') IS NOT NULL")[0][0] else []
    lines = [f"📋 <b>Tình trạng ngày {today:%d/%m/%Y}</b>", ""]
    for site, cats in cfg.items():
        ok, skipped, last = log.get(site, (0, 0, None))
        total = len(cats)
        icon = "✅" if ok >= total else ("⏳" if ok else "⬜")
        line = f"{icon} <b>{SITE_NAMES.get(site, site)}</b>: {ok}/{total} danh mục · {num(n_rows.get(site, 0))} SP"
        if skipped:
            line += f" · {skipped} danh mục lỗi"
        lines.append(line)
    lines.append("<i>✅ đủ · ⏳ đang thu thập / còn thiếu · ⬜ chưa bắt đầu</i>")

    try:
        with airflow_db() as af:
            run = rows(af, """SELECT run_id, state, start_date, end_date FROM dag_run
                              WHERE dag_id = 'crawl_fnb' ORDER BY start_date DESC NULLS LAST LIMIT 1""")
            test = rows(af, """SELECT state, end_date FROM task_instance
                               WHERE dag_id IN ('crawl_fnb', 'transform_only') AND task_id = 'dbt_test'
                                 AND state IN ('success', 'failed')
                               ORDER BY end_date DESC NULLS LAST LIMIT 1""")
        lines.append("")
        if run:
            _, state, start, end = run[0]
            lines.append(f"🔄 Lượt <code>crawl_fnb</code> gần nhất: <b>{esc(state)}</b> "
                         f"(bắt đầu {fmt_time(start)}, xong {fmt_time(end)})")
        if test:
            state, end = test[0]
            lines.append(f"🧪 Kiểm thử dbt gần nhất: {'✅ đạt' if state == 'success' else '❌ lỗi'} lúc {fmt_time(end)}")
    except psycopg2.Error as exc:
        lines.append(f"(không đọc được trạng thái Airflow: {type(exc).__name__})")
    if alerts:
        names = {"anomaly": "bất thường", "recovered": "đã khôi phục", "digest": "bản tin"}
        lines.append("🔔 Đã gửi hôm nay: " + ", ".join(f"{n} {names.get(k, k)}" for k, n in alerts))
    return "\n".join(lines)


# --------------------------------------------------------------------------- /bantin
def cmd_bantin(_args: str) -> str:
    # ngày mới nhất của bản marts ĐÃ CÔNG BỐ (DuckDB, đã qua dbt_test) – không đọc marts trên PostgreSQL
    d = marts_rows("""SELECT max(f.snapshot_date) FROM marts.fct_price_daily f
                      JOIN marts.dim_site s ON s.site = f.site WHERE s.site_type = 'Siêu thị'""")[0][0]
    if d is None:
        return "Chưa có dữ liệu."
    with warehouse() as conn:   # PostgreSQL chỉ để đọc nhật ký thu thập (số danh mục đã xong)
        return build_digest(conn, d) or "Chưa có dữ liệu."


# --------------------------------------------------------------------------- /gia
_VN = ("àáạảãâầấậẩẫăằắặẳẵ", "a"), ("èéẹẻẽêềếệểễ", "e"), ("ìíịỉĩ", "i"), ("òóọỏõôồốộổỗơờớợởỡ", "o"), \
      ("ùúụủũưừứựửữ", "u"), ("ỳýỵỷỹ", "y"), ("đ", "d")
VN_FROM = "".join(s for s, _ in _VN)
VN_TO = "".join(t * len(s) for s, t in _VN)


def strip_accents(s: str) -> str:
    return s.lower().translate(str.maketrans(VN_FROM, VN_TO))


def cmd_gia(args: str) -> str:
    if not args.strip():
        return ("Gõ tên sản phẩm sau lệnh, ví dụ:\n<code>/gia sữa tươi vinamilk 1 lít</code>\n"
                "<code>/gia nuoc mam nam ngu</code>")
    return gia_text(args) or f"Không tìm thấy sản phẩm nào khớp “{esc(args)}”. Thử bớt từ hoặc gõ ngắn hơn."


def gia_text(args: str, label: str | None = None) -> str | None:
    """Bảng so giá cho từ khóa (`label` = câu người dùng gõ, để hiển thị); None nếu không có sản phẩm nào khớp."""
    words = [w for w in strip_accents(args).split() if w]
    if not words:
        return None
    cond = " AND ".join(["translate(lower(pr.product_name), %(vf)s, %(vt)s) LIKE %(w" + str(i) + ")s"
                         for i in range(len(words))])
    params = {"vf": VN_FROM, "vt": VN_TO, **{f"w{i}": f"%{w}%" for i, w in enumerate(words)}}
    # bản marts đã công bố (DuckDB, đã qua dbt_test); translate/lower/LIKE chạy như trên PostgreSQL
    found = marts_rows(f"""
        SELECT s.site_name, pr.product_name, f.price_vnd, f.discount_pct, f.std_unit, f.std_unit_price_vnd,
               f.snapshot_date
        FROM marts.fct_price_daily f
        JOIN marts.dim_product pr ON pr.product_key = f.product_key
        JOIN marts.dim_site s ON s.site = f.site
        JOIN (SELECT site, max(snapshot_date) AS d FROM marts.fct_price_daily GROUP BY 1) l
          ON l.site = f.site AND l.d = f.snapshot_date
        WHERE {cond}
        LIMIT 3000""", params)
    if not found:
        return None
    units = [r[4] for r in found if r[4]]
    unit = max(set(units), key=units.count) if units else None
    def price_key(r):   # so theo đơn giá chuẩn nếu có, không thì theo giá bán
        return r[5] if unit else r[2]

    best: dict[str, tuple] = {}
    for r in found:
        if (unit and r[4] != unit) or price_key(r) is None:
            continue
        if r[0] not in best or price_key(r) < price_key(best[r[0]]):
            best[r[0]] = r
    ranked = sorted(best.values(), key=price_key)
    per_site = {}
    for r in found:
        per_site[r[0]] = per_site.get(r[0], 0) + 1
    lines = [f"🔎 <b>{esc((label or args).strip()[:80])}</b> – {len(found)} sản phẩm khớp ở {len(per_site)} website",
             f"Rẻ nhất mỗi website theo {'đơn giá đ/' + esc(unit) if unit else 'giá bán'}:", ""]
    medals = ["🥇", "🥈", "🥉"]
    for i, (site, name, price, disc, u, unit_price, d) in enumerate(ranked):
        tag = medals[i] if i < 3 else "▫️"
        promo = f" (KM -{int(disc)}%)" if disc else ""
        price_txt = f"{num(unit_price)}đ/{esc(u)} · giá bán {num(price)}đ" if unit else f"{num(price)}đ"
        lines.append(f"{tag} <b>{esc(site)}</b>: {price_txt}{promo}\n     {esc(name[:80])}")
    if len(ranked) >= 2:
        a, b = float(price_key(ranked[0])), float(price_key(ranked[-1]))
        if a:
            lines += ["", f"Chênh lệch rẻ nhất – đắt nhất: {dec(100.0 * (b - a) / a)}%"]
    lines.append(f"<i>Dữ liệu lần thu thập mới nhất của mỗi website. Tên khác nhau giữa các siêu thị nên kết quả "
                 f"có thể gồm các quy cách khác nhau – xem kỹ tên sản phẩm.</i>")
    return "\n".join(lines)


# --------------------------------------------------------------------------- tin nhắn thường (không phải lệnh)
GREETING = re.compile(r"^(hi+|hello|helo|hey|alo+|chao|xin chao|chao bot|yo|e+|ey|bot oi|bot|start)\b")
THANKS = re.compile(r"\b(cam on|thank|thanks|tks|thx|ok+|oke+|okela|hay qua|good|tot qua|xin)\b")
# từ chỉ ý hỏi giá – bỏ đi để còn lại tên sản phẩm
PRICE_FILLER = re.compile(
    r"\b(cho (minh|toi|tui|tao|em|t) hoi|cho hoi|hoi|tim|tra|xem|check|gia( ca)?|bao nhieu( tien)?|"
    r"o dau|cho nao|sieu thi nao|noi nao|re nhat|dat nhat|re hon|re|dat|nhat|mua|ban|"
    r"the nao|sao|vay|v|nhi|a|ha|oi|nha|nhe|di|voi|duoc|dc|la|hom nay|bay gio)\b")
# "không"/"có" có thể là tên sản phẩm ("sữa không đường") -> chỉ bỏ khi là đuôi / đầu câu hỏi
EDGE_FILLER = re.compile(r"^(co|dang co)\s+|\s+(khong|ko|k|chua|ha|vay)$")

GREETING_REPLIES = [
    "👋 Chào bạn! Mình là bot tra giá thực phẩm của đồ án ELT. Thử gõ tên một món hàng xem, ví dụ "
    "<b>sữa tươi vinamilk</b> hay <b>mì hảo hảo</b> – mình so giá 5 siêu thị cho.",
    "Hello 😄 Nhắn mình tên sản phẩm (vd. <b>nước mắm nam ngư</b>), mình chỉ chỗ rẻ nhất. Gõ /help để xem thêm.",
    "Chào nha! Hôm nay muốn so giá món gì? Gõ thử <b>trứng gà</b>, <b>gạo st25</b>… hoặc /bantin xem bản tin giá.",
]
THANKS_REPLIES = [
    "Không có chi 😊 Cần so giá món nào cứ nhắn tên món nhé.",
    "Rất vui được giúp! Mai nhớ xem /bantin để biết siêu thị nào đang giảm giá nha.",
    "👍 Có gì cứ hỏi, mình trực 24/7 (miễn là máy chủ còn bật 😅).",
]
FALLBACK_REPLIES = [
    "🤔 Mình chưa hiểu lắm. Mình chuyên so giá thực phẩm thôi – thử gõ tên món hàng, ví dụ <b>sữa tươi</b>.",
    "Câu này khó quá, mình chỉ giỏi tra giá 😅 Gõ tên sản phẩm (vd. <b>dầu ăn tường an</b>) hoặc /help nhé.",
    "Mình không tìm thấy sản phẩm nào khớp câu đó. Thử gõ ngắn hơn, chỉ tên + thương hiệu, như <b>mì hảo hảo</b>.",
    "Hmm, chưa thấy món đó trong 5 siêu thị mình theo dõi. Thử /bantin xem hôm nay có gì giảm giá không?",
]


def handle_text(text: str) -> str:
    """Hiểu tin nhắn thường: chào hỏi, cảm ơn, hỏi giá / gõ tên sản phẩm -> tra giá; còn lại -> gợi ý."""
    t = re.sub(r"[^\w\s]", " ", strip_accents(text))
    t = re.sub(r"\s+", " ", t).strip()
    if not t:
        return random.choice(GREETING_REPLIES)
    if GREETING.match(t) and len(t.split()) <= 3:
        return random.choice(GREETING_REPLIES)
    if THANKS.search(t) and len(t.split()) <= 4:
        return random.choice(THANKS_REPLIES)
    query = EDGE_FILLER.sub("", t)
    query = EDGE_FILLER.sub("", re.sub(r"\s+", " ", PRICE_FILLER.sub(" ", query)).strip()).strip()
    if len(query) >= 2 and len(query.split()) <= 8:
        found = gia_text(query, label=text)
        if found:
            return found
    return random.choice(FALLBACK_REPLIES)


# --------------------------------------------------------------------------- /link (Cloudflare Quick Tunnel)
# (tên, địa chỉ metrics nội bộ của container cloudflared, ghi chú đăng nhập). Link https://<ngẫu-nhiên>.trycloudflare.com
# đổi mỗi lần container tunnel khởi động lại -> bot hỏi định kỳ, thấy đổi thì tự gửi link mới vào nhóm.
TUNNELS = [
    ("📊 Dashboard", "http://tunnel:20241/quicktunnel", "đăng nhập bằng tài khoản dashboard được cấp"),
    ("🛠 Airflow", "http://tunnel-airflow:20241/quicktunnel", "tài khoản quyền User (xem, chạy DAG; không vào Admin)"),
]
LINK_CHECK_SECONDS = 60
LINK_STATE = Path("/opt/airflow/data/state/tunnel_links.json")   # link đã gửi gần nhất (không gửi lại khi bot khởi động lại)


def tunnel_links() -> dict[str, str | None]:
    links = {}
    for name, url, _ in TUNNELS:
        try:
            host = requests.get(url, timeout=3).json().get("hostname")
        except Exception:      # tunnel đang tắt / đang xin link
            host = None
        links[name] = f"https://{host}" if host else None
    return links


def links_text(links: dict[str, str | None], header: str) -> str:
    lines = [header]
    for name, _, note in TUNNELS:
        url = links.get(name)
        lines.append(f"{name}: {esc(url)}\n   <i>{note}</i>" if url
                     else f"{name}: <i>chưa có (tunnel đang tắt hoặc đang xin link)</i>")
    lines.append("\nLink tự đổi mỗi ngày lúc 05:00 (hoặc khi mất kết nối) – bot sẽ tự gửi link mới.")
    return "\n".join(lines)


def cmd_link(_args: str) -> str:
    return links_text(tunnel_links(), "🔗 <b>Link công khai hiện tại</b>")


def _load_sent_links() -> dict:
    try:
        return json.loads(LINK_STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def announce_new_links(sent: dict) -> dict:
    """Có link mới (khác link đã gửi) -> gửi vào TELEGRAM_CHAT_ID. Trả về danh sách link đã gửi (cập nhật)."""
    links = tunnel_links()
    if not any(url and url != sent.get(name) for name, url in links.items()):
        return sent
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if chat_id:
        reply(int(chat_id), links_text(links, "🔗 <b>Link công khai mới</b>"))
    sent = {**sent, **{k: v for k, v in links.items() if v}}
    try:
        LINK_STATE.parent.mkdir(parents=True, exist_ok=True)
        LINK_STATE.write_text(json.dumps(sent), encoding="utf-8")
    except OSError as exc:
        print(f"Không lưu được {LINK_STATE}: {exc}")
    print("Đã gửi link công khai mới")
    return sent


# --------------------------------------------------------------------------- vòng lặp chính
HANDLERS = {"start": lambda a: HELP, "help": lambda a: HELP, "status": cmd_status, "bantin": cmd_bantin,
            "gia": cmd_gia, "link": cmd_link}


def handle(msg: dict, allowed: set[int]) -> None:
    chat_id = msg["chat"]["id"]
    text = (msg.get("text") or "").strip()
    if time.time() - msg.get("date", 0) > MAX_AGE_SECONDS:
        return
    if chat_id not in allowed:
        print(f"Từ chối chat {chat_id}")
        reply(chat_id, "🔒 Đây là bot riêng của một đồ án tốt nghiệp, chỉ phục vụ người vận hành hệ thống.")
        return
    m = re.match(r"^/(\w+)(?:@\w+)?\s*(.*)$", text, re.S)
    if not m:
        try:
            call("sendChatAction", chat_id=chat_id, action="typing")
            reply(chat_id, handle_text(text))
        except Exception:
            traceback.print_exc()
            reply(chat_id, random.choice(FALLBACK_REPLIES))
        return
    cmd, args = m.group(1).lower(), m.group(2)
    fn = HANDLERS.get(cmd)
    if fn is None:
        reply(chat_id, f"Không có lệnh /{esc(cmd)}. Gõ /help để xem các lệnh.")
        return
    try:
        call("sendChatAction", chat_id=chat_id, action="typing")
        reply(chat_id, fn(args))
    except Exception as exc:   # một lệnh lỗi không làm dừng bot
        traceback.print_exc()
        reply(chat_id, f"⚠️ Lỗi khi xử lý lệnh /{esc(cmd)}: {esc(type(exc).__name__)}")


def main() -> None:
    if not os.environ.get("TELEGRAM_BOT_TOKEN"):
        print("Chưa cấu hình TELEGRAM_BOT_TOKEN -> bot không chạy. Ngủ 1 giờ rồi thử lại.")
        time.sleep(3600)
        return
    allowed = allowed_chats()
    print(f"Bot khởi động; {len(allowed)} chat được phép")
    try:
        setup_profile()
    except Exception as exc:
        print(f"Không đặt được lời giới thiệu: {exc}")
    offset, backoff = None, 5
    sent_links, next_link_check = _load_sent_links(), 0.0
    while True:
        if time.monotonic() >= next_link_check:
            next_link_check = time.monotonic() + LINK_CHECK_SECONDS
            try:
                sent_links = announce_new_links(sent_links)
            except Exception as exc:
                print(f"Lỗi kiểm tra link tunnel: {type(exc).__name__}: {str(exc)[:200]}")
        try:
            # long polling: Telegram giữ kết nối tối đa 50 giây chờ tin mới
            updates = call("getUpdates", http_timeout=70, timeout=50, offset=offset, allowed_updates=["message"])
            backoff = 5
            for u in updates:
                offset = u["update_id"] + 1
                if "message" in u:
                    handle(u["message"], allowed)
        except Exception as exc:
            print(f"Lỗi vòng lặp: {type(exc).__name__}: {str(exc)[:200]}; thử lại sau {backoff}s")
            time.sleep(backoff)
            backoff = min(backoff * 2, 300)


if __name__ == "__main__":
    main()

#!/bin/sh
# Chạy cloudflared Quick Tunnel (link *.trycloudflare.com miễn phí) và tự xin link mới khi cần:
#   1) mất kết nối tới Cloudflare quá 5 phút (/ready trả 503) – link cũ đã bị thu hồi nhưng cloudflared vẫn chạy
#      và vẫn báo link cũ (sự cố 11/12/2026: mất mạng 00:12, QUIC không nối lại được suốt 15 giờ);
#   2) mỗi ngày lúc ROTATE_AT (giờ Việt Nam) – link công khai đổi hằng ngày.
# Bot Telegram đọc link qua http://<tên service>:20241/quicktunnel, thấy đổi thì tự gửi link mới vào nhóm.
# Biến môi trường: TARGET_URL (bắt buộc), ROTATE_AT (vd. 05:00; để trống = không đổi theo ngày).
set -u
: "${TARGET_URL:?cần TARGET_URL}"
ROTATE_AT="${ROTATE_AT:-}"
METRICS=127.0.0.1:20241
CHECK_EVERY=30          # giây giữa hai lần kiểm tra /ready
MAX_BAD=10              # 10 lần x 30 giây = 5 phút mất kết nối liên tục thì xin link mới
backoff=30              # chờ trước khi xin lại khi cloudflared thoát quá nhanh (vd. lỗi 429 giới hạn số lần xin link)

log() { echo "$(date '+%Y-%m-%d %H:%M:%S') [run_tunnel] $*"; }

while true; do
    # http2 (TCP 443) thay vì QUIC (UDP): ổn định hơn trên mạng gia đình, nối lại được sau khi mất mạng
    cloudflared tunnel --no-autoupdate --protocol http2 --metrics 0.0.0.0:20241 --url "$TARGET_URL" &
    pid=$!
    started=$(date +%s)
    bad=0
    reason="cloudflared tự thoát"
    while kill -0 "$pid" 2>/dev/null; do
        sleep "$CHECK_EVERY"
        if wget -q -T 5 -O /dev/null "http://$METRICS/ready"; then
            bad=0
        else
            bad=$((bad + 1))
        fi
        uptime=$(( $(date +%s) - started ))
        if [ "$bad" -ge "$MAX_BAD" ]; then
            reason="mất kết nối Cloudflare hơn 5 phút"
        elif [ -n "$ROTATE_AT" ] && [ "$(date +%H:%M)" = "$ROTATE_AT" ] && [ "$uptime" -gt 3600 ]; then
            reason="đổi link hằng ngày lúc $ROTATE_AT"
        else
            continue
        fi
        log "$reason -> dừng cloudflared để xin link mới"
        kill "$pid" 2>/dev/null
        break
    done
    wait "$pid" 2>/dev/null
    ran=$(( $(date +%s) - started ))
    if [ "$ran" -lt 120 ]; then
        log "cloudflared chạy chưa tới 2 phút ($reason) -> chờ ${backoff}s rồi thử lại"
        sleep "$backoff"
        backoff=$(( backoff * 2 > 900 ? 900 : backoff * 2 ))
    else
        backoff=30
        sleep 5
    fi
done

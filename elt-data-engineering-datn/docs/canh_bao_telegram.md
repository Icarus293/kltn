# Bot cảnh báo Telegram – @elt_gia_fnb_tuan_bot

Bot làm 2 việc:
1. **Tự động gửi thông báo** (4 loại, bên dưới) – do Airflow gửi trong lúc chạy DAG.
2. **Trả lời lệnh** khi bạn nhắn – do container `elt-telegram-bot` xử lý.

## Lệnh (bấm nút "Menu" cạnh ô nhập tin để chọn)

| Lệnh | Bot trả lời |
|---|---|
| `/start`, `/help` | Giới thiệu bot, danh sách lệnh, ý nghĩa các loại thông báo |
| `/status` | Tiến độ thu thập hôm nay của 8 website (✅ đủ · ⏳ còn thiếu · ⬜ chưa bắt đầu), lượt `crawl_fnb` gần nhất, kết quả kiểm thử dbt gần nhất, số thông báo đã gửi hôm nay |
| `/bantin` | Bản tin giá của ngày gần nhất có dữ liệu (giống bản tin 📊 tự động) |
| `/gia <tên>` | Tìm sản phẩm ở mọi siêu thị, xếp hạng rẻ nhất theo đơn giá chuẩn (đ/kg, đ/lít…), kèm chênh lệch rẻ – đắt. Gõ có dấu hay không dấu đều được: `/gia sữa tươi vinamilk`, `/gia nuoc mam nam ngu` |

**Nhắn chữ thường (không cần lệnh)** – bot hiểu theo quy tắc, không dùng AI:
- chào hỏi ("hi", "alo bot ơi") → chào lại, gợi ý cách dùng;
- cảm ơn ("cảm ơn", "ok") → đáp lại;
- hỏi giá / gõ tên sản phẩm ("giá sữa tươi bao nhiêu", "nước mắm nam ngư ở đâu rẻ nhất?", "có giò lụa không",
  "mì hảo hảo") → bỏ các từ hỏi (giá, bao nhiêu, ở đâu, rẻ nhất…) rồi tra giá như `/gia`;
- câu không liên quan / không tìm thấy sản phẩm → trả lời vui kèm gợi ý (chọn ngẫu nhiên vài mẫu câu).

Mẹo cho `/gia`: gõ ít từ, đặc trưng (thương hiệu + loại). Mỗi website ghi quy cách một kiểu ("1 lít", "1L"),
nên thêm "1 lít" có thể làm mất kết quả của website ghi "1L".

Chỉ chat id trong `TELEGRAM_ALLOWED_CHAT_IDS` (mặc định = `TELEGRAM_CHAT_ID`) dùng được lệnh; người lạ tìm
thấy bot sẽ nhận câu từ chối. Bot bỏ qua tin nhắn gửi lúc bot đang tắt (cũ hơn 2 phút).

Lời giới thiệu ("What can this bot do?"), mô tả ngắn và menu lệnh được bot tự đặt mỗi lần khởi động – sửa
trong `plugins/fnb/telegram_bot.py` (`DESCRIPTION`, `SHORT_DESCRIPTION`, `COMMANDS`, `HELP`) rồi
`docker compose restart telegram-bot`. Ảnh đại diện: nhắn `/setuserpic` cho @BotFather.

## Thông báo tự động

Có 4 loại tin, nhận biết qua biểu tượng đầu tin.

| Biểu tượng | Loại tin | Khi nào gửi | Bạn cần làm gì |
|---|---|---|---|
| 🔴 | **Tác vụ lỗi** | Một bước trong Airflow bị lỗi (sau khi đã tự thử lại mà vẫn lỗi) | Bấm link "Mở log trên Airflow" xem lỗi |
| 🟠 | **Số sản phẩm bất thường** | Một danh mục hôm nay ít hơn một nửa bình thường, hoặc lỗi 2 lần liền | Chạy lại danh mục đó theo lệnh có sẵn trong tin |
| ✅ | **Đã khôi phục** | Danh mục từng bị báo 🟠 nay đã lấy đủ lại | Không cần làm gì |
| 📊 | **Bản tin giá** | Mỗi ngày 1 lần, sau khi dữ liệu đã qua kiểm thử | Đọc để nắm tình hình giá |

---

## Tin cũ tự cập nhật / tự xóa

Mỗi tin bot gửi được lưu mã (bảng `raw._telegram_message`) để về sau sửa hoặc xóa:

| Tình huống | Bot tự làm |
|---|---|
| Tin 🔴 tác vụ lỗi, sau đó tác vụ đó **chạy lại thành công trong cùng lượt** (bấm *Clear* trên Airflow sau khi sửa, hoặc lần thử lại tự qua) | Sửa tin thành "✅ **Đã khắc phục** – chạy lại thành công lúc …" |
| Tin 🟠 bất thường, sau đó danh mục được thu thập đủ lại | Sửa dòng của danh mục đó thành ✅; mọi danh mục đã khôi phục thì đổi tiêu đề thành "✅ Đã khôi phục" (không gửi thêm tin mới) |
| Lượt chạy bị **xóa khỏi Airflow** (xóa tay trên giao diện, hoặc DAG `maintenance_cleanup` dọn lúc 23:50) | Xóa hẳn tin của lượt đó. Telegram chỉ cho bot xóa tin gửi trong **48 giờ**; tin cũ hơn được sửa thành "🗑 Lượt chạy … đã được dọn" |

Xóa tay trên giao diện Airflow thì tin sẽ biến mất ở lượt kiểm tra giờ kế tiếp (tác vụ `check_anomalies` của
`crawl_fnb` có bước đồng bộ). Lưu ý: "đã khắc phục" chỉ nhận ra khi chạy lại **trong cùng lượt**; nếu sửa xong bạn
tạo một lượt mới thì tin lỗi cũ vẫn giữ nguyên cho tới khi lượt cũ bị dọn. Các tin gửi trước 09/12/2026 không có mã
nên phải xóa tay.

## 🔴 Tác vụ lỗi

Gửi khi một tác vụ của DAG `crawl_fnb` hoặc `transform_only` lỗi **sau khi đã hết lần tự thử lại**
(lỗi tạm thời tự khỏi ở lần thử lại thì không báo). Tin gồm: tên DAG, tên tác vụ, lượt chạy, nội dung lỗi và
link mở log.

Thường gặp:
- `parse_load_site[...]`: một website không lấy được danh mục nào trong ngày → website có thể đổi giao diện
  hoặc chặn truy cập.
- `dbt_test`: dữ liệu không qua kiểm tra chất lượng → dữ liệu ngày đó **không** được đưa lên dashboard
  (dashboard vẫn giữ dữ liệu cũ, đúng).

## 🟠 Số sản phẩm bất thường

Hệ thống so số sản phẩm **từng danh mục** hôm nay với **trung vị 7 ngày trước**. Báo khi:
- hôm nay còn **dưới 50%** trung vị, hoặc
- hôm nay **chưa có dữ liệu** và danh mục đã **lỗi 2 lần** (hệ thống ngừng thử lại trong ngày).

Chỉ xét danh mục có ít nhất 2 ngày lịch sử và trung vị từ 20 sản phẩm trở lên. Mỗi danh mục báo tối đa
1 lần/ngày.

Nếu website có công bố tổng số sản phẩm (Co.op Online, Lotte Mart, Kingfoodmart…), tin ghi thêm
*"Website vẫn công bố N sản phẩm → lỗi ở bước tải trang, không phải hết hàng"*.

**Cách xử lý:** vào Airflow → DAG `crawl_fnb` → nút ▶ **Trigger DAG w/ config** → dán đoạn trong tin, ví dụ
`{"sites": ["cooponline"], "categories": ["thit"], "force": true}` → Trigger.

## ✅ Đã khôi phục

Gửi khi danh mục **đã từng bị báo 🟠 trong ngày** nay đã đủ dữ liệu (đạt từ 90% trung vị, hoặc đủ số website
công bố). Để bạn biết sự cố đã xong mà không phải tự kiểm tra.

## 📊 Bản tin giá siêu thị (mỗi ngày 1 lần)

**Thời điểm gửi:** khi **mọi danh mục trong ngày đã xong**, hoặc **từ 9h sáng** dù còn thiếu (lúc đó tin ghi rõ
chỗ thiếu). Bản tin chỉ dùng dữ liệu đã qua kiểm thử; ngày nào kiểm thử lỗi thì không gửi.

**Nội dung:**

1. **Từng siêu thị** (5 siêu thị):
   - số sản phẩm và **% chênh so với lần thu thập trước**;
   - số danh mục đã lấy được / tổng số danh mục;
   - % sản phẩm đang giảm giá;
   - số sản phẩm tăng giá (bao nhiêu do *hết khuyến mãi*), giảm giá (bao nhiêu do *khuyến mãi*);
   - số sản phẩm bắt đầu khuyến mãi.

   Dòng có **⚠️** = thiếu danh mục hoặc số sản phẩm giảm hơn 15% so với lần trước → dữ liệu siêu thị đó có
   thể chưa đủ, nên đối chiếu trước khi dùng. (Siêu thị GO! không công bố tổng số sản phẩm, nên đây là cách
   duy nhất để thấy GO! bị thiếu.)

2. **🏷 Khuyến mãi mới sâu nhất:** 5 sản phẩm vừa bắt đầu khuyến mãi với mức giảm cao nhất, kèm giá gốc → giá
   mới.

3. **📉 Giảm giá mạnh nhất so với lần trước:** 5 sản phẩm giảm giá nhiều nhất, kèm **nguyên nhân**:
   - *bắt đầu KM* / *KM sâu hơn*: giảm do khuyến mãi (tạm thời);
   - *giá niêm yết giảm*: siêu thị hạ giá bán thật (không phải khuyến mãi).

---

## Cấu hình và vận hành

- Token và chat id nằm trong `docker/.env` (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`) – **không** đưa lên
  GitHub. Để trống thì hệ thống vẫn chạy, cảnh báo chỉ ghi vào log.
- Đổi token (nếu lộ): nhắn `/revoke` cho @BotFather → sửa `TELEGRAM_BOT_TOKEN` trong `.env` →
  `docker compose up -d` trong thư mục `docker/`.
- Muốn cả nhóm (vd. GVHD) cùng nhận: thêm bot vào nhóm Telegram, đổi `TELEGRAM_CHAT_ID` thành id nhóm (số âm).
- Gửi tin thử: `docker exec -w /opt/airflow/plugins elt-airflow-scheduler python -m fnb.alerts "xin chào"`
- Lịch sử đã gửi: bảng `raw._alert_log` (ngày, loại, khóa, đã gửi thành công chưa). Gửi lỗi (mất mạng) thì
  lượt chạy sau tự gửi lại.
- Ngưỡng (đổi trong `plugins/fnb/alerts.py`): `DROP_RATIO = 0.5`, `MIN_MEDIAN = 20`, `DIGEST_HOUR = 9`,
  `SITE_DROP_WARN = -15`. Sửa xong phải khởi động lại scheduler.

Mã nguồn: `plugins/fnb/alerts.py` (thông báo tự động), `plugins/fnb/telegram_bot.py` (lệnh; dịch vụ
`telegram-bot` trong `docker/docker-compose.yml`); gắn vào DAG ở `dags/dag_crawl_fnb.py` (tác vụ `check_anomalies`,
`send_digest`, `on_failure_callback`) và `dags/dag_transform_only.py` (`on_failure_callback`).

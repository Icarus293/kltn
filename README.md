# Xây dựng hệ thống ELT tự động hóa thu thập dữ liệu doanh nghiệp phục vụ phân tích và hỗ trợ ra quyết định kinh doanh trong lĩnh vực thương mại điện tử

> **Khóa luận tốt nghiệp** – Trường Đại học Văn Lang · Khoa Công nghệ Thông tin · Chuyên ngành Công nghệ dữ liệu
> Sinh viên thực hiện: **Ngô Anh Tuấn** · Giảng viên hướng dẫn: **ThS. Nguyễn Thái Anh** · Năm 2026

Hệ thống **tự động thu thập mỗi ngày giá sản phẩm công khai** trên kênh thương mại điện tử của **5 siêu thị** và
**3 chuỗi F&B** tại Việt Nam, lưu trữ và biến đổi theo mô hình **ELT** (Extract – Load – Transform), kiểm soát chất
lượng dữ liệu qua từng tầng, rồi phục vụ người ra quyết định qua **dashboard có phân quyền theo phòng ban** và **bot
Telegram**. Toàn bộ chạy bằng **Docker Compose**, điều phối bằng **Apache Airflow** – từ website đến dashboard không
cần thao tác tay.

| Chỉ số | Giá trị |
|---|---|
| Nguồn dữ liệu | **8 website** (5 siêu thị + 3 chuỗi F&B), **184 danh mục** |
| Khối lượng | ~**36.600 sản phẩm/ngày**; **636.482 dòng** sau 19 ngày (03–21/12/2026) |
| Biến đổi | dbt 4 tầng: **28 model**, 3 seed, 14 bảng marts |
| Kiểm tra chất lượng | **128 kiểm tra** tự động (127 bắt buộc + 1 cảnh báo) |
| Ghép sản phẩm giữa siêu thị | ~**3.900 nhóm** cùng một sản phẩm, độ chính xác ≈ **88%** |
| Phục vụ | Dashboard Streamlit **10 trang**, **10 vai trò**; bot Telegram cảnh báo + bản tin + tra giá |

---

## Mục lục
1. [Bài toán](#1-bài-toán)
2. [Kiến trúc](#2-kiến-trúc)
3. [Công nghệ](#3-công-nghệ)
4. [Nguồn dữ liệu và thu thập có trách nhiệm](#4-nguồn-dữ-liệu-và-thu-thập-có-trách-nhiệm)
5. [Điều phối bằng Airflow](#5-điều-phối-bằng-airflow)
6. [Mô hình dữ liệu với dbt](#6-mô-hình-dữ-liệu-với-dbt)
7. [Ghép cùng một sản phẩm giữa các siêu thị](#7-ghép-cùng-một-sản-phẩm-giữa-các-siêu-thị)
8. [Kiểm soát chất lượng và giám sát](#8-kiểm-soát-chất-lượng-và-giám-sát)
9. [Dashboard và phân quyền](#9-dashboard-và-phân-quyền)
10. [Bot Telegram](#10-bot-telegram)
11. [Cài đặt và chạy](#11-cài-đặt-và-chạy)
12. [Cấu trúc thư mục](#12-cấu-trúc-thư-mục)
13. [Hạn chế và hướng phát triển](#13-hạn-chế-và-hướng-phát-triển)

---

## 1. Bài toán

Doanh nghiệp bán lẻ và F&B cần biết giá thị trường để định giá, đàm phán nhập hàng và lên chương trình khuyến mãi.
Giá công khai nằm rải rác trên nhiều website thương mại điện tử, mỗi web một cấu trúc, một cách ghi quy cách, và chỉ
hiển thị **giá của hôm nay** – không lưu lại thì mất. Theo dõi thủ công vừa tốn công vừa không so sánh được.

**Người dùng mục tiêu:** các phòng ban của một doanh nghiệp bán lẻ / F&B quy mô vừa và nhỏ – ban quản lý, định giá &
thu mua, marketing, kinh doanh F&B – và bộ phận vận hành hệ thống dữ liệu.

**Câu hỏi hệ thống trả lời được:**
- Cùng một nhóm hàng (thịt, sữa, gia vị, đồ uống…), siêu thị nào rẻ hơn và chênh bao nhiêu – tính theo **đơn giá
  chuẩn** đ/kg, đ/lít?
- Với **cùng một sản phẩm** (ví dụ cùng loại sữa, cùng quy cách), siêu thị nào bán rẻ nhất?
- Mỗi ngày có bao nhiêu sản phẩm đang giảm giá, giảm sâu bao nhiêu, đợt giảm bắt đầu từ khi nào?
- Giá thay đổi thế nào theo ngày: tăng, giảm, bắt đầu / kết thúc khuyến mãi?
- Các chuỗi thức ăn nhanh định giá combo so với món lẻ thế nào?

**Trọng tâm kỹ thuật:** tự động hóa trọn luồng ELT, thu thập dữ liệu web có trách nhiệm, kiểm soát chất lượng dữ liệu
qua từng tầng, giám sát và cảnh báo khi có sự cố.

---

## 2. Kiến trúc

```mermaid
flowchart LR
    subgraph WEB["Website nguồn (8)"]
        SM["5 siêu thị<br/>Bách Hóa Xanh · Lotte Mart<br/>Co.op Online · Kingfoodmart · GO!"]
        FB["3 chuỗi F&B<br/>Lotteria · Domino's<br/>The Coffee House"]
    end
    subgraph DOCKER["Docker Compose"]
        SEL["Selenium Grid<br/>(tối đa 3 Chrome)"]
        subgraph AF["Airflow – DAG crawl_fnb"]
            C["crawl_site<br/>lưu HTML gốc"]
            P["parse_load_site<br/>tách sản phẩm"]
            T["dbt seed / run / test"]
            L["load_duckdb"]
        end
        HTML[("HTML gốc<br/>theo ngày")]
        subgraph PG["PostgreSQL – warehouse"]
            RAW["raw"] --> STG["staging"] --> INT["intermediate"] --> MART["marts"]
        end
        DUCK[("DuckDB")]
        DASH["Dashboard Streamlit<br/>đăng nhập + phân quyền"]
        BOT["Bot Telegram"]
    end
    USER(["Người dùng<br/>các phòng ban"])
    WEB -- "HTTP qua Chrome" --> SEL
    C -- "điều khiển" --> SEL
    C --> HTML --> P --> RAW
    T -. "chạy" .-> STG
    MART --> L --> DUCK --> DASH
    AF -- "cảnh báo, bản tin" --> BOT
    PG -- "tra giá" --> BOT
    DASH --> USER
    BOT --> USER
```

**Luồng xử lý**, tự chạy mỗi ngày từ 05:05:

| # | Bước | Công cụ |
|---|---|---|
| 1 | **Extract:** mở trang web, tải đủ sản phẩm, lưu HTML gốc | Airflow + Selenium |
| 2 | **Load:** tách sản phẩm từ HTML, nạp nguyên trạng vào tầng raw | Python + PostgreSQL |
| 3 | **Transform:** staging → intermediate → marts (chuẩn hóa quy cách, đơn giá, ghép sản phẩm) | dbt |
| 4 | **Test:** kiểm tra chất lượng; lỗi thì dừng, không đẩy dữ liệu sai ra dashboard | dbt test |
| 5 | **Serve:** chép tầng marts sang DuckDB cho dashboard; gửi bản tin giá qua Telegram | DuckDB, Streamlit, Telegram |

Tách riêng bước lưu HTML gốc và bước tách dữ liệu giúp **parse lại** khi sửa parser mà không phải cào lại website.

**Các container:**

| Container | Vai trò | Cổng |
|---|---|---|
| `elt-postgres` | PostgreSQL 16: database `airflow` (metadata) + `warehouse` (dữ liệu) | 5433 |
| `elt-airflow-webserver` | Giao diện Airflow | 8080 |
| `elt-airflow-scheduler` | Lập lịch và chạy task (LocalExecutor), chứa cả dbt | – |
| `elt-selenium` | Chrome điều khiển từ xa, tối đa 3 phiên cùng lúc | 4444, 7900 (xem trình duyệt) |
| `elt-dashboard` | Dashboard Streamlit, chỉ đọc file DuckDB | 8501 |
| `elt-telegram-bot` | Bot Telegram: trả lời lệnh và tin nhắn của người dùng | – |
| `elt-tunnel`, `elt-tunnel-airflow` | (tùy chọn) link công khai qua Cloudflare Quick Tunnel | – |

Các cổng chỉ mở trên máy chạy hệ thống (`127.0.0.1`); người ngoài truy cập qua link Cloudflare, không cần mở cổng mạng.

---

## 3. Công nghệ

| Thành phần | Công nghệ | Ghi chú |
|---|---|---|
| Điều phối | Apache Airflow 2.10.5 (Python 3.12) | TaskFlow API, dynamic task mapping, callback cảnh báo |
| Thu thập | Selenium Grid 4 – Chrome headless | Chrome DevTools để chặn request bị robots.txt cấm |
| Kho dữ liệu | PostgreSQL 16 | schema `raw`, `staging`, `intermediate`, `marts`; `pg_trgm` cho so khớp tên |
| Biến đổi & kiểm thử | dbt 1.10 (dbt-postgres) | virtualenv riêng để không xung đột thư viện với Airflow |
| Phân tích / phục vụ | DuckDB 1.1 | bản sao tầng marts dạng một file |
| Dashboard | Streamlit 1.68 + ECharts | đăng nhập, phân quyền theo vai trò |
| Cảnh báo & tra cứu | Telegram Bot API | gửi, tự cập nhật và tự dọn tin nhắn |
| Triển khai | Docker Compose, Cloudflare Tunnel | |

**Tái lập được:** mỗi môi trường Python có một cặp `requirements` (cần gói gì) + `constraints` (đúng phiên bản của
mọi gói, kể cả gói phụ thuộc) – build lại luôn ra cùng một môi trường. Image Selenium và cloudflared được ghim theo
digest. Image dashboard (phần mở ra ngoài) được quét lỗ hổng bằng Trivy và cài bản vá hệ điều hành khi build.

| Môi trường | Cần gói gì | Khóa phiên bản |
|---|---|---|
| Airflow | `requirements.txt` | `constraints.txt` (384 gói) |
| dbt | `requirements-dbt.txt` | `constraints-dbt.txt` (56 gói) |
| Dashboard | `dashboard/requirements.txt` | `dashboard/constraints.txt` (36 gói) |

Airflow và dbt phải tách 2 môi trường: 29 gói dùng chung cần phiên bản khác nhau (vd. `protobuf` 4.x so với 6.x),
cài chung thì pip báo không giải được phụ thuộc.

---

## 4. Nguồn dữ liệu và thu thập có trách nhiệm

| Website | Loại | Danh mục | Sản phẩm/ngày | Cách lấy đủ dữ liệu | Độ phủ |
|---|---|---|---|---|---|
| **Co.op Online** | Siêu thị | 44 | ~11.700 | Bấm "Xem thêm sản phẩm" đến đủ số web công bố | 100% |
| **Lotte Mart** (kho `vi-nsg`) | Siêu thị | 17 | ~9.100 | Cuộn trang đến đủ số web công bố | 100% |
| **Kingfoodmart** | Siêu thị cao cấp | 13 | ~7.000 | Cuộn tải tiếp (infinite scroll) | ~71% |
| **Siêu thị GO!** (GO! An Lạc) | Đại siêu thị | 16 | ~6.300 | Xác nhận siêu thị, bấm "Xem thêm", không tải ảnh | web không ghi tổng |
| **Bách Hóa Xanh** | Siêu thị | 86 | ~2.300 | Bấm "Xem thêm" đến hết | web không ghi tổng |
| **The Coffee House** | Chuỗi cà phê | 1 menu | 71 món | Trang đặt hàng hiện sẵn menu | – |
| **Domino's Pizza** | Chuỗi pizza | 6 | 68 món | Dữ liệu có sẵn trong HTML | – |
| **Lotteria** | Gà rán / burger | 1 menu | 71 món | Mở trang menu, cuộn hết | – |

Số sản phẩm/ngày: trung bình 15–21/12/2026.

**Vì sao cần Selenium:** HTML ban đầu của phần lớn các web không chứa đủ giá – dữ liệu chỉ hiện sau khi trình duyệt
chạy JavaScript (gọi API nội bộ, bấm "Xem thêm", chọn siêu thị).

**Nguyên tắc thu thập có trách nhiệm:**
- Chỉ lấy **dữ liệu công khai**: không đăng nhập, không tạo tài khoản, không vượt CAPTCHA, không gọi API có chữ ký bảo mật.
- Đọc robots.txt trước mỗi trang và **tự chặn cả các request ngầm** mà robots.txt cấm. Không tải được robots.txt (mất
  mạng, máy chủ lỗi) thì **coi như bị cấm** theo RFC 9309 – hệ thống thử lại sau, không cào "mò".
- Nghỉ 3 giây giữa các trang; mỗi website chỉ một trình duyệt, đi tuần tự; chạy vào sáng sớm.
- Web bắt buộc chọn cửa hàng mới hiện giá → chọn **một cửa hàng công khai cố định** và ghi rõ (GO! An Lạc, TP.HCM).

**Website đã khảo sát nhưng không dùng:** KFC (trang trắng khi chạy headless), WinMart và Phúc Long (robots.txt cấm
đường dẫn cần để hiển thị trang), AEON eShop và McDonald's (chặn truy cập tự động – 403), MM Mega Market (robots.txt chặt).

---

## 5. Điều phối bằng Airflow

### DAG `crawl_fnb` – chạy hằng ngày

```mermaid
flowchart LR
    A[ensure_raw_tables] --> B[list_targets] --> C["crawl_site [8]<br/>3 web song song"] --> D["parse_load_site [8]"]
    D --> E[summarize]
    D --> X[check_anomalies]
    D --> F{has_new_data} --> G[dbt_seed] --> H[dbt_run] --> I[dbt_test]
    I --> J[dbt_docs_generate]
    I --> K[load_duckdb] --> M[send_digest]
```

| Task | Làm gì |
|---|---|
| `list_targets` | Đọc danh sách (web, danh mục), bỏ phần đã thu thập hôm nay |
| `crawl_site` | Mỗi website một task (dynamic mapping), tối đa 3 web cùng lúc; lưu HTML gốc nén theo ngày |
| `parse_load_site` | Tách sản phẩm → xóa snapshot cùng ngày rồi nạp lại (**idempotent**, chạy lại không trùng) → ghi nhật ký thu thập. Một web lỗi không chặn các web khác |
| `check_anomalies` | So số sản phẩm từng danh mục với trung vị 7 ngày; sụt mạnh (dấu hiệu web đổi giao diện) → cảnh báo Telegram |
| `has_new_data` | Không có dữ liệu mới thì bỏ qua toàn bộ bước dbt |
| `dbt_seed` → `dbt_run` → `dbt_test` | Dựng 28 model, chạy 128 kiểm tra; lỗi → dừng, không nạp DuckDB |
| `dbt_docs_generate` | Sinh tài liệu và sơ đồ lineage |
| `load_duckdb` | Chép 14 bảng marts sang DuckDB, đối soát số dòng từng bảng, ghi file tạm rồi mới thay file chính |
| `send_digest` | Gửi bản tin giá trong ngày qua Telegram (độ đầy đủ dữ liệu, biến động, khuyến mãi mới sâu nhất) |

- **Lịch** `5 5-23 * * *`: lượt chính lúc 05:05, các giờ sau chỉ thu thập những danh mục còn thiếu hoặc bị lỗi.
- **Chịu lỗi:** danh mục lỗi được ghi lý do và thử lại ở lượt sau; task chỉ báo lỗi khi toàn bộ danh mục của một web
  hỏng. Lỗi tạm thời (mất mạng khi đọc robots.txt) được thử lại và không tính vào giới hạn bỏ qua trong ngày.
- **Không mất trắng khi chạy quá lâu:** mỗi website có ngân sách thời gian 150 phút – hết ngân sách thì dừng mở danh
  mục mới, nạp phần đã xong, phần còn lại lượt sau cào tiếp; lần thử lại trong cùng lượt dùng lại HTML đã lưu, chỉ
  cào các danh mục còn thiếu.
- **Cảnh báo:** mọi task lỗi tự gửi tin Telegram (`on_failure_callback`); khi chạy lại thành công, tin đó tự chuyển
  thành "✅ Đã khắc phục" (`on_success_callback`).
- **Phát hiện website đổi giao diện:** 3 danh mục liên tiếp mở được trang nhưng không thấy sản phẩm → dừng website đó
  trong lượt (không chờ vô ích qua mọi danh mục) và gửi cảnh báo Telegram kèm ảnh chụp trang.
- **Thời gian** một lượt đầy đủ: ~2–3,5 giờ (12/2026, phần lớn là website chậm nhất); dbt + DuckDB ~10–20 phút.
- **Tham số khi chạy tay:** chọn `sites` / `categories`, `force` để thu thập lại, `show_browser` để xem trình duyệt
  tự cào (dùng khi demo).

### Các DAG khác

| DAG | Lịch | Làm gì |
|---|---|---|
| `transform_only` | chạy tay | Chỉ chạy dbt + nạp DuckDB từ dữ liệu raw đã có, không cào web. Tham số `full_refresh`, `select` |
| `maintenance_cleanup` | 23:50 hằng ngày | Dọn lịch sử các lượt chạy rỗng / lỗi cũ trong Airflow và dọn tin Telegram tương ứng |
| `smoke_test_local_env` | chạy tay | Kiểm tra nhanh môi trường sau khi cài (PostgreSQL warehouse, DuckDB, dbt) |

---

## 6. Mô hình dữ liệu với dbt

```mermaid
flowchart LR
    subgraph RAW[raw]
        R1[(fnb_product_snapshot)]
        R2[(_ingestion_log)]
    end
    subgraph STG[staging]
        S1["5 model siêu thị"]
        S3["3 model menu F&B"]
        S4[stg_ingestion_log]
    end
    subgraph INT[intermediate]
        I1[int_products_unioned] --> I2[int_products_deduped] --> I3[int_product_pack_parsed] --> I4[int_price_changes]
    end
    subgraph MART[marts]
        M1[dim_site / dim_category / dim_date / dim_product]
        M2[fct_price_daily]
        M3[mart_category_compare]
        M4[mart_promotion]
        M5[mart_fnb_menu]
        M6[mart_crawl_quality]
        M7[mart_product_pairs] --> M8[mart_product_match]
    end
    R1 --> S1 & S3
    R2 --> S4
    S1 --> I1
    I3 & I4 --> M2
    M2 --> M3 & M4
    I3 --> M7
    S3 --> M5
    S4 --> M6
```

| Tầng | Vai trò | Lưu dạng |
|---|---|---|
| **raw** | Dữ liệu nguyên trạng do Airflow nạp: 1 dòng = 1 sản phẩm × 1 web × 1 ngày (23 cột, giữ cả JSON gốc) | bảng |
| **staging** | Làm sạch, đổi tên, ép kiểu; mỗi nguồn một model | view |
| **intermediate** | Gộp 5 siêu thị, loại trùng, **tách quy cách → đơn giá chuẩn**, so giá với lần thu thập trước | view; `int_product_pack_parsed` là bảng **nạp tăng dần** |
| **marts** | Mô hình hình sao + bảng tổng hợp cho dashboard + kết quả ghép sản phẩm | bảng |

**Tách quy cách → đơn giá chuẩn:** mỗi web ghi quy cách một kiểu, nên phải quy về cùng đơn vị mới so sánh được.

| Cách ghi trên web | Hiểu là | Kết quả |
|---|---|---|
| `Lốc 24 Lon … 320ml` | số bao bì × dung tích | 7.680ml |
| `Thùng 12 lô 4 hộp 180ml` | số lô × số hộp × dung tích | 8.640ml |
| `Hộp 272g (16 gói)` | khối lượng đã là tổng | 272g |
| `Thùng 48x110ml`, `180ml x 4` | số lượng × dung tích | 5.280ml, 720ml |
| `Hộp 30 trứng` | tính theo quả | đ/quả |
| `Bia 1664 lon` | số trong tên thương hiệu → bỏ qua | 330ml |

Tỉ lệ tách được 95,8–98,8% tùy siêu thị; đối chiếu với đơn giá Bách Hóa Xanh ghi sẵn trên web: khớp 91,6% (sai số 5%).

**Bảng marts:**

| Bảng | Mỗi dòng là | Dùng để |
|---|---|---|
| `dim_site`, `dim_category`, `dim_date`, `dim_product` | web / nhóm / ngày / sản phẩm | Bảng mô tả |
| `dim_product_image` | sản phẩm / món | Link ảnh công khai mới nhất (không tải ảnh về) |
| `fct_price_daily` | sản phẩm × ngày | Giá, giảm giá, đơn giá chuẩn, biến động so với lần trước |
| `mart_category_compare` | ngày × siêu thị × nhóm | Số sản phẩm, % giảm giá, đơn giá trung vị đ/kg, đ/lít |
| `mart_price_dynamics` | ngày × siêu thị | Nhịp độ đổi giá, bắt đầu / hết khuyến mãi so với ngày liền trước |
| `mart_promotion` | ngày × sản phẩm đang giảm | Mức giảm, bậc giảm, ngày bắt đầu đợt giảm |
| `mart_promo_episode` | đợt khuyến mãi của một sản phẩm | Ngày bắt đầu, ngày kết thúc, số ngày kéo dài |
| `mart_fnb_menu` | ngày × món | Combo / món lẻ, khẩu phần, giá mỗi người |
| `mart_crawl_quality` | ngày × web | Tỉ lệ danh mục thành công, độ phủ, thời gian cào |
| `mart_product_pairs` | cặp sản phẩm ở 2 siêu thị | Cặp ứng viên cùng sản phẩm, độ giống tên |
| `mart_product_match` | sản phẩm × nhóm ghép | Nhóm "cùng một sản phẩm" giữa các siêu thị |

Danh mục của các web được gom về **17 nhóm chuẩn** (seed `seed_category_groups`) để so sánh chéo giữa các siêu thị.

---

## 7. Ghép cùng một sản phẩm giữa các siêu thị

So theo trung vị nhóm hàng cho biết mặt bằng giá, nhưng không trả lời được "cùng một hộp sữa thì mua ở đâu rẻ nhất".
Các siêu thị không dùng chung mã sản phẩm (chỉ một web có mã vạch), nên hệ thống ghép theo **tên + quy cách** – bài
toán *entity resolution*:

1. **Chia khối (blocking):** chỉ so các sản phẩm cùng nhóm hàng, cùng loại đơn vị (kg / lít / cái), cùng số gói, và
   quy cách lệch không quá 5% – giảm số cặp phải so từ hàng trăm triệu xuống vài trăm nghìn.
2. **So tên:** độ giống trigram (`pg_trgm`) trên tên đã chuẩn hóa (bỏ dấu, bỏ từ quảng cáo).
3. **Chọn cặp:** giữ cặp là **lựa chọn tốt nhất của nhau theo cả hai chiều**, độ giống ≥ ngưỡng 0,7; loại cặp chênh
   giá quá 2,5 lần (gần như chắc chắn ghép sai).
4. **Gom nhóm:** nối các cặp thành nhóm sản phẩm bằng thành phần liên thông (recursive CTE).
5. **Đánh giá:** đối chiếu với **140 cặp đã gán nhãn** (seed `seed_product_match_labels`) để chọn ngưỡng.

Kết quả: ~3.900 nhóm (21/12/2026); **độ chính xác ≈ 88%**, độ bao phủ ≈ 62% ở ngưỡng 0,7. Chỉ số giá trên
cùng sản phẩm cho kết luận khác với cách so theo trung vị nhóm hàng – ví dụ Co.op Online rẻ nhất ở ~54% sản phẩm
ghép được, trong khi Bách Hóa Xanh nhỉnh hơn mặt bằng ~1,5%.

---

## 8. Kiểm soát chất lượng và giám sát

| Tầng | Kiểm soát | Khi vi phạm |
|---|---|---|
| Thu thập | robots.txt; **độ phủ** = số lấy được / số web công bố | Ghi vào nhật ký thu thập |
| Parse → raw | Số sản phẩm tách được = số dòng nạp; nạp trong 1 transaction | Danh mục bị bỏ qua có lý do, thử lại lượt sau |
| raw | `dbt source freshness`: cảnh báo sau 30 giờ, lỗi sau 72 giờ không có dữ liệu mới | Phát hiện pipeline ngừng nạp |
| staging | Khóa không trùng, giá > 0, giá gốc ≥ giá bán, giá trị hợp lệ | `dbt_test` lỗi → không nạp DuckDB |
| intermediate | 1 dòng / sản phẩm / ngày; đơn giá > 0; đối chiếu đơn giá với web | Lỗi → dừng (đối chiếu chỉ cảnh báo) |
| marts | Quan hệ fact → dim, ràng buộc logic giữa các cột, nhãn ghép sản phẩm | `dbt_test` lỗi → không nạp DuckDB |
| DuckDB | Đối soát số dòng PostgreSQL ↔ DuckDB | Lệch → giữ nguyên file cũ |

**Giám sát khi vận hành:**
- **Task lỗi** → tin cảnh báo Telegram kèm tên task, lần thử và link log; chạy lại thành công thì tin tự cập nhật.
- **Web đổi cấu trúc** (số sản phẩm một danh mục sụt mạnh so với trung vị 7 ngày, hoặc danh mục bỏ cuộc) → cảnh báo
  bất thường; khi danh mục phục hồi, dòng tương ứng trong tin tự đánh dấu đã khôi phục.
- **Lịch sử chạy gọn:** DAG `maintenance_cleanup` dọn lượt chạy rỗng / lỗi cũ và xóa tin Telegram của lượt đã dọn.

---

## 9. Dashboard và phân quyền

Streamlit + ECharts, hai giao diện sáng (nền kem, mặc định) và tối; màu cố định cho từng website trên mọi trang (lấy
từ logo, thêm họa tiết cho các web cùng tông để người mù màu vẫn phân biệt). Dashboard đọc file DuckDB ở chế độ chỉ
đọc và tự nhận dữ liệu mới sau mỗi lượt DAG chạy.

| Trang | Nội dung |
|---|---|
| Giới thiệu | "Quầy trưng bày" các sản phẩm giảm sâu nhất của từng web (ảnh thật), thẻ 8 thương hiệu dẫn tới trang chi tiết |
| Tổng quan | Thẻ KPI có xu hướng theo ngày, thẻ từng website, tỉ lệ khuyến mãi theo ngày, cơ cấu và mức khuyến mãi theo nhóm hàng |
| Phân tích từng siêu thị | Hồ sơ một siêu thị: quy mô, giá so với nơi rẻ nhất còn lại (từng sản phẩm), khuyến mãi, nhịp độ đổi giá, danh mục |
| So sánh siêu thị | Tab nhóm hàng (đơn giá trung vị, chỉ số giá, bảng nhiệt) và tab đối chiếu hai siêu thị |
| So giá cùng mặt hàng | Tab bảng so giá cùng một sản phẩm giữa các siêu thị và tab giỏ hàng mẫu |
| Khuyến mãi | Bậc giảm giá, nhóm hàng giảm nhiều, sản phẩm giảm sâu nhất kèm ảnh và link |
| Biến động & nhịp độ giá | Tăng / giảm giá theo nhóm, phân bố mức thay đổi, lịch sử giá một sản phẩm, tần suất đổi giá |
| Menu F&B | So sánh 3 chuỗi, thực đơn có ảnh, khoảng giá theo nhóm món, combo so với món lẻ, giá mỗi người |
| Giám sát vận hành | Tỉ lệ thu thập thành công từng web, dòng thời gian cào, số dòng nạp và thời gian cào theo ngày |
| Tài khoản & phân quyền | Ma trận vai trò × trang, danh sách tài khoản |

**Tương tác:**
- **Drill-down** trên 6 trang: bấm cột, lát tròn hay ô màu để lọc danh sách sản phẩm bên dưới; chip "Đang lọc ✕" để
  bỏ chọn.
- **Lịch dữ liệu** ở khung phải: chọn ngày cho các trang phân tích theo ngày; kèm tình trạng thu thập của 8 web.
- **Thanh trên:** tìm sản phẩm ở cả 8 web (gõ không dấu vẫn được), chuông thông báo dữ liệu (web chưa có dữ liệu
  ngày mới, danh mục lỗi), tài khoản.
- **Cài đặt** ở thanh bên: giao diện sáng / tối, làm mới dữ liệu, bỏ mọi bộ lọc, bật / tắt lịch, in trang.
- Số định dạng kiểu Việt Nam (1.200 · 22,6%); mở thanh bên hoặc lịch thì nội dung thu nhỏ đều thay vì xếp lại;
  xuất Excel kèm sheet thông tin (bộ lọc, người xuất, thời điểm).

**Đăng nhập và vai trò** – tách nhiệm vụ (chỉ Data Engineer thấy vận hành và tài khoản), quyền tối thiểu theo công
việc, quyền **xem** tách khỏi quyền **xuất Excel**:

| Vai trò | Dành cho | Trang được xem | Xuất Excel |
|---|---|---|---|
| `admin` | Data Engineer (team Data, IT) | Tất cả 10 trang, gồm giám sát vận hành và phân quyền | ✓ |
| `lanh_dao` | Ban lãnh đạo | Mọi trang phân tích | – |
| `da` | Data Analyst, BI | Mọi trang phân tích | ✓ |
| `ba` | Business Analyst | Mọi trang phân tích | ✓ |
| `dinh_gia` | Định giá & thu mua | Tổng quan, từng siêu thị, so sánh, so giá cùng mặt hàng, khuyến mãi, biến động giá | ✓ |
| `marketing` | Marketing | Tổng quan, từng siêu thị, khuyến mãi, biến động giá, menu F&B | ✓ |
| `sales` | Kinh doanh, cửa hàng | Tổng quan, từng siêu thị, so giá cùng mặt hàng, khuyến mãi | – |
| `tai_chinh` | Tài chính – kế toán | Tổng quan, so sánh, so giá cùng mặt hàng, biến động giá | ✓ |
| `fnb` | Kinh doanh F&B | Tổng quan, menu F&B | ✓ |
| `viewer` | Khách xem thử | Giới thiệu, tổng quan, từng siêu thị | – |

Mọi vai trò đều xem được trang Giới thiệu. Trang không được phép thì không hiện trong menu và không mở được bằng link.

Tài khoản khai báo qua biến môi trường `DASHBOARD_USERS`; mật khẩu lưu dạng băm PBKDF2-SHA256 (200.000 vòng, có
salt), tạo bằng `python dashboard/auth.py hash "<mật khẩu>"`.

---

## 10. Bot Telegram

Bot vừa **chủ động thông báo** vừa **trả lời khi được hỏi**; chỉ những chat được cấp phép (`TELEGRAM_ALLOWED_CHAT_IDS`)
mới dùng được.

| Loại | Nội dung |
|---|---|
| 🔴 Cảnh báo lỗi | Task Airflow lỗi; tự chuyển thành ✅ khi chạy lại thành công |
| ⚠️ Cảnh báo bất thường | Danh mục sụt số sản phẩm / bỏ cuộc – dấu hiệu web đổi giao diện |
| 📊 Bản tin hằng ngày | Độ đầy đủ dữ liệu, số sản phẩm tăng / giảm giá và nguyên nhân, khuyến mãi mới sâu nhất |
| `/status` | Tình trạng thu thập hôm nay của từng web |
| `/bantin` | Bản tin giá mới nhất |
| `/gia <tên>` | So giá một sản phẩm ở các siêu thị (gõ có dấu hay không dấu đều được) |
| Tin nhắn thường | Hiểu câu hỏi giá kiểu "sữa tươi vinamilk giá bao nhiêu", chào hỏi, cảm ơn |

Mọi tin bot gửi đều được lưu lại để **tự cập nhật hoặc tự xóa** khi sự cố đã được khắc phục hay lượt chạy đã được dọn.

---

## 11. Cài đặt và chạy

**Yêu cầu:** Docker Desktop (khuyến nghị ≥ 8 GB RAM cho Docker – Selenium cần ~4,5 GB lúc cao điểm).

```bash
cd elt-data-engineering-datn/docker
cp .env.example .env          # điền mật khẩu, khóa bí mật, (tùy chọn) token bot Telegram, tài khoản dashboard
docker compose up -d          # lần đầu build image vài phút
docker compose ps             # kiểm tra các container đang chạy
```

| Giao diện | Địa chỉ |
|---|---|
| Airflow | http://localhost:8080 (tài khoản admin khai báo trong `.env`) |
| Dashboard | http://localhost:8501 (tài khoản khai báo trong `DASHBOARD_USERS`) |
| Selenium Grid / xem trình duyệt | http://localhost:4444/ui · http://localhost:7900 |
| PostgreSQL | `localhost:5433`, database `warehouse` |

Trong Airflow: bật DAG `crawl_fnb` và `maintenance_cleanup` để tự chạy mỗi ngày, hoặc bấm ▶ để chạy ngay. Dùng DAG
`transform_only` khi chỉ muốn chạy lại dbt + DuckDB.

**Chạy dbt và kiểm thử bằng lệnh:**

```bash
docker exec elt-airflow-scheduler bash -c "cd /opt/airflow/dbt && dbt seed && dbt run && dbt test"
docker cp tests/test_fnb_base.py elt-airflow-scheduler:/tmp/
docker exec -w /tmp elt-airflow-scheduler python -m unittest -v test_fnb_base
```

**Link công khai** (Cloudflare Quick Tunnel, không cần mở cổng mạng): hai container `tunnel` (dashboard) và
`tunnel-airflow` tự chạy cùng hệ thống. Link đổi mỗi lần tunnel khởi động lại – bot Telegram tự gửi link mới vào
nhóm; gõ `/link` để xem link hiện tại.

```bash
docker compose stop tunnel tunnel-airflow                 # tắt link công khai khi không cần
docker logs elt-tunnel 2>&1 | grep trycloudflare          # xem link thủ công
```

> Sửa code trong `plugins/` thì chạy `docker compose restart airflow-scheduler` trước lượt chạy kế tiếp.
> Dừng hệ thống bằng `docker compose stop`. **Không** dùng `docker compose down -v` – lệnh này xóa volume dữ liệu.

---

## 12. Cấu trúc thư mục

```
elt-data-engineering-datn/
├── docker/                        cấu hình Docker – chạy `docker compose` tại đây
│   ├── docker-compose.yml
│   ├── .env.example
│   ├── dockerfiles/               Dockerfile.airflow, Dockerfile.dashboard (+ .dockerignore)
│   └── postgres/init/             tạo database warehouse lần đầu
├── requirements.txt, constraints.txt            thư viện Airflow (+ khóa phiên bản)
├── requirements-dbt.txt, constraints-dbt.txt    thư viện dbt (+ khóa phiên bản)
├── dags/                          crawl_fnb, transform_only, maintenance_cleanup, smoke_test
├── plugins/fnb/                   crawler (1 module / website), robots.txt, nạp dữ liệu, chép DuckDB,
│                                  cảnh báo Telegram, bot, dọn dẹp
├── dbt/                           models (staging, intermediate, marts), seeds, tests
├── dashboard/                     ứng dụng Streamlit: đăng nhập, phân quyền, 10 trang (nội dung tab ở sections/)
├── scripts/                       bổ sung link ảnh sản phẩm cho các ngày cũ từ HTML gốc
├── tests/                         kiểm thử đơn vị phần dùng chung của crawler
├── docs/                          tài liệu bot Telegram
├── sql/                           truy vấn khám phá dữ liệu
└── crawl-airflow-selenium/        bản thử nghiệm Selenium + Airflow ban đầu
```

---

## 13. Hạn chế và hướng phát triển

**Hạn chế:**
- Hệ thống chạy trên máy cá nhân: ngày máy tắt hoặc mất mạng không có dữ liệu (website chỉ hiển thị giá hiện tại).
- Chuỗi dữ liệu còn ngắn (từ 03/12/2026) – các phân tích xu hướng theo thời gian cần thêm thời gian tích lũy.
- Các website không công bố số lượng đã bán; giá phụ thuộc khu vực (dùng một kho / cửa hàng cố định).
- Một số web chậm hoặc không tải đủ: GO! ~1–2,5 giờ/lượt – danh mục lớn phải bấm "Xem thêm" hơn 150 lần trên một
  trang ngày càng dài (trình duyệt chậm dần; đã giảm ~1/3 thời gian bằng CSS `content-visibility`), web không có
  phân trang hay URL danh mục con; Kingfoodmart độ phủ ~71%.
- Lần cào thiếu (dưới 80% trung vị 7 ngày) được tự cào lại ở lượt sau, nhưng ngày máy tắt sớm thì có thể vẫn thiếu.
- Ghép sản phẩm theo tên mới bao phủ ~62% cặp đúng; vẫn còn khoảng 12% cặp ghép sai.

**Hướng phát triển:**
- Chạy trên máy chủ 24/7; triển khai bằng Kubernetes (vd. K3s) khi cần mở rộng.
- Cải thiện ghép sản phẩm: thêm đặc trưng thương hiệu, mô hình học máy, gán nhãn thêm.
- Dashboard theo hướng công cụ BI: xuất Excel, danh sách theo dõi, người dùng tự tạo biểu đồ.
- Link cố định bằng tên miền riêng + Cloudflare Access.

---

**Tác giả:** Ngô Anh Tuấn – Khóa luận tốt nghiệp, chuyên ngành Công nghệ dữ liệu, Trường Đại học Văn Lang.

# Xây dựng hệ thống ELT tự động hóa thu thập dữ liệu doanh nghiệp phục vụ phân tích và hỗ trợ ra quyết định kinh doanh trong lĩnh vực thương mại điện tử

> **Khóa luận tốt nghiệp** – Trường Đại học Văn Lang · Khoa Công nghệ Thông tin · Chuyên ngành Công nghệ dữ liệu
> Sinh viên thực hiện: **Ngô Anh Tuấn** · Giảng viên hướng dẫn: **ThS. Nguyễn Thái Anh** · Năm 2026

Hệ thống **tự động thu thập mỗi ngày giá sản phẩm công khai** của **5 siêu thị** và **3 chuỗi F&B** tại Việt Nam, biến
đổi theo mô hình **ELT**, kiểm soát chất lượng qua từng tầng, rồi phục vụ người dùng qua **dashboard có phân quyền** và
**bot Telegram**. Toàn bộ chạy bằng **Docker Compose**, điều phối bằng **Apache Airflow**, không cần thao tác tay.

| Chỉ số | Giá trị |
|---|---|
| Nguồn dữ liệu | **8 website**, **184 danh mục** |
| Khối lượng | ~**36.500 dòng/ngày**; **856.006 dòng** sau 25 ngày (03–27/12/2026) |
| Biến đổi | dbt 4 tầng: **32 model**, 18 bảng marts, **146 kiểm tra** tự động |
| Ghép sản phẩm giữa siêu thị | **3.830 nhóm**, độ chính xác ≈ **88%** |
| Phục vụ | Dashboard Streamlit **14 trang**, **10 vai trò**; bot Telegram |

---

## Mục lục
1. [Bài toán](#1-bài-toán)
2. [Kiến trúc](#2-kiến-trúc)
3. [Công nghệ](#3-công-nghệ)
4. [Nguồn dữ liệu và thu thập có trách nhiệm](#4-nguồn-dữ-liệu-và-thu-thập-có-trách-nhiệm)
5. [Điều phối bằng Airflow](#5-điều-phối-bằng-airflow)
6. [Mô hình dữ liệu với dbt](#6-mô-hình-dữ-liệu-với-dbt)
7. [Ghép cùng một sản phẩm giữa các siêu thị](#7-ghép-cùng-một-sản-phẩm-giữa-các-siêu-thị)
8. [Kiểm soát chất lượng](#8-kiểm-soát-chất-lượng)
9. [Dashboard và phân quyền](#9-dashboard-và-phân-quyền)
10. [Bot Telegram](#10-bot-telegram)
11. [Cài đặt và chạy](#11-cài-đặt-và-chạy)
12. [Cấu trúc thư mục](#12-cấu-trúc-thư-mục)
13. [Hạn chế và hướng phát triển](#13-hạn-chế-và-hướng-phát-triển)

---

## 1. Bài toán

Giá công khai nằm rải rác trên nhiều website, mỗi web một cấu trúc, và chỉ hiển thị **giá của hôm nay** – không lưu
lại thì mất. Hệ thống giúp các phòng ban của doanh nghiệp bán lẻ / F&B (lãnh đạo, định giá, marketing, kinh doanh)
trả lời:
- Cùng nhóm hàng, siêu thị nào rẻ hơn – tính theo **đơn giá chuẩn** đ/kg, đ/lít?
- Với **cùng một sản phẩm**, mua ở đâu rẻ nhất?
- Hôm nay bao nhiêu sản phẩm giảm giá, giảm sâu bao nhiêu, giá biến động ra sao?
- Các chuỗi F&B định giá combo so với món lẻ thế nào?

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

| # | Bước | Công cụ |
|---|---|---|
| 1 | **Extract:** mở web, tải đủ sản phẩm, lưu HTML gốc | Airflow + Selenium |
| 2 | **Load:** tách sản phẩm từ HTML, nạp nguyên trạng vào tầng raw | Python + PostgreSQL |
| 3 | **Transform:** staging → intermediate → marts | dbt |
| 4 | **Test:** kiểm tra chất lượng; lỗi thì dừng, không đẩy dữ liệu sai ra dashboard | dbt test |
| 5 | **Serve:** chép marts sang DuckDB cho dashboard; gửi bản tin Telegram | DuckDB, Streamlit, Telegram |

Lưu HTML gốc tách khỏi bước tách dữ liệu nên khi sửa parser chỉ cần **parse lại**, không phải cào lại web.

| Container | Vai trò | Cổng |
|---|---|---|
| `elt-postgres` | PostgreSQL 16: `airflow` (metadata) + `warehouse` (dữ liệu) | 5433 |
| `elt-airflow-webserver` / `-scheduler` | Giao diện và chạy task Airflow (scheduler chứa cả dbt) | 8080 |
| `elt-selenium` | Chrome điều khiển từ xa, tối đa 3 phiên | 4444, 7900 |
| `elt-dashboard` | Dashboard Streamlit, chỉ đọc DuckDB | 8501 |
| `elt-telegram-bot` | Bot Telegram | – |
| `elt-tunnel`, `elt-tunnel-airflow` | (tùy chọn) link công khai qua Cloudflare Quick Tunnel | – |

Mọi cổng chỉ mở trên `127.0.0.1`; truy cập từ ngoài đi qua tunnel (dashboard có đăng nhập).

---

## 3. Công nghệ

| Thành phần | Công nghệ |
|---|---|
| Điều phối | Apache Airflow 2.10.5 (Python 3.12) |
| Thu thập | Selenium Grid 4 – Chrome headless |
| Kho dữ liệu | PostgreSQL 16 (`pg_trgm` để so khớp tên) |
| Biến đổi & kiểm thử | dbt 1.10 (virtualenv riêng, tránh xung đột thư viện với Airflow) |
| Phục vụ | DuckDB 1.1, Streamlit 1.68 + ECharts |
| Cảnh báo & tra cứu | Telegram Bot API |
| Triển khai | Docker Compose, Cloudflare Tunnel |

Mỗi môi trường Python có `requirements` + `constraints` khóa đúng phiên bản mọi gói nên build lại luôn ra cùng một
môi trường.

---

## 4. Nguồn dữ liệu và thu thập có trách nhiệm

| Website | Loại | Danh mục | Dòng / sản phẩm* |
|---|---|---|---|
| **Co.op Online** | Siêu thị | 44 | 11.721 / 11.721 |
| **Lotte Mart** (kho `vi-nsg`) | Siêu thị | 17 | 9.324 / 8.621 |
| **Kingfoodmart** | Siêu thị cao cấp | 13 | 7.015 / 6.909 (~73% số web công bố) |
| **Siêu thị GO!** (GO! An Lạc) | Đại siêu thị | 16 | 5.949 / 5.874 |
| **Bách Hóa Xanh** | Siêu thị | 86 | 2.343 / 2.343 |
| **The Coffee House** · **Domino's** · **Lotteria** | Chuỗi F&B | 8 | ~70 món mỗi chuỗi |

\* ngày 27/12/2026. Một sản phẩm thuộc nhiều danh mục được ghi một dòng ở mỗi danh mục nên số dòng có thể lớn hơn số sản phẩm.

Cần Selenium vì phần lớn web chỉ hiện giá sau khi chạy JavaScript (bấm "Xem thêm", cuộn trang, chọn siêu thị).

**Nguyên tắc:**
- Chỉ lấy **dữ liệu công khai**: không đăng nhập, không vượt CAPTCHA, không gọi API có chữ ký.
- Tuân thủ robots.txt, chặn cả request ngầm bị cấm; không đọc được robots.txt thì **coi như bị cấm** (RFC 9309).
- Nghỉ 3 giây giữa các trang, mỗi web một trình duyệt, chạy sáng sớm.
- Web bắt buộc chọn cửa hàng → chọn **một cửa hàng công khai cố định** (GO! An Lạc, TP.HCM).
- Đã rà soát điều khoản sử dụng của cả 8 website (26–27/12/2026). Domino's và Lotteria có điều khoản hạn chế truy cập
  tự động, nên hệ thống chỉ mở vài trang menu mỗi ngày. Dữ liệu chỉ dùng trong phạm vi khóa luận, không công bố lại,
  không dùng thương mại.

---

## 5. Điều phối bằng Airflow

```mermaid
flowchart LR
    A[ensure_raw_tables] --> B[list_targets] --> C["crawl_site [8]<br/>3 web song song"] --> D["parse_load_site [8]"]
    A --> Q[check_freshness]
    D --> E[summarize]
    D --> X[check_anomalies]
    D --> F{has_new_data} --> G[dbt_seed] --> H[dbt_run] --> I[dbt_test]
    I --> J[dbt_docs_generate]
    I --> K[load_duckdb] --> M[send_digest]
```

| Task | Làm gì |
|---|---|
| `list_targets` | Lấy danh sách (web, danh mục), bỏ phần đã thu thập hôm nay |
| `crawl_site` | Mỗi web một task (dynamic mapping), tối đa 3 web cùng lúc; lưu HTML gốc |
| `parse_load_site` | Tách sản phẩm, nạp lại theo ngày (**idempotent**); một web lỗi không chặn web khác |
| `check_freshness` | `dbt source freshness` chạy đầu lượt, song song thu thập; quá 30 / 72 giờ không có dữ liệu mới → Telegram |
| `check_anomalies` | Số sản phẩm sụt mạnh so với 7 ngày trước → cảnh báo Telegram |
| `dbt_*` | Dựng 32 model, chạy 146 kiểm tra; lỗi → dừng, không nạp DuckDB |
| `load_duckdb` | Chép 18 bảng marts sang DuckDB, đối soát số dòng rồi mới thay file |
| `send_digest` | Gửi bản tin giá trong ngày qua Telegram |

- **Lịch** `5 5-23 * * *`: lượt chính 05:05, các giờ sau chỉ cào phần còn thiếu hoặc lỗi.
- **Chịu lỗi:** danh mục lỗi được thử lại ở lượt sau; web chạy quá lâu thì nạp phần đã xong, phần còn lại cào tiếp sau.
- **Cảnh báo:** task lỗi → tin Telegram, chạy lại thành công thì tin tự chuyển "✅ Đã khắc phục"; web đổi giao diện →
  dừng web đó và gửi cảnh báo kèm ảnh chụp trang.
- **Thời gian:** lượt thu thập chính trung vị 146 phút; biến đổi + kiểm tra + công bố DuckDB trung vị ~13 phút.
- **Chịu mất mạng ngắn:** `AIRFLOW__SCHEDULER__STALE_DAG_THRESHOLD=1800` (mặc định 50 giây làm Airflow gỡ DAG khi
  máy rớt mạng, sự cố 24–25/12/2026).

| DAG khác | Lịch | Làm gì |
|---|---|---|
| `transform_only` | chạy tay | Chỉ chạy dbt + nạp DuckDB, không cào web |
| `maintenance_cleanup` | 23:50 | Dọn lượt chạy rỗng / lỗi cũ và tin Telegram tương ứng |
| `smoke_test_local_env` | chạy tay | Kiểm tra nhanh môi trường sau khi cài |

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

| Tầng | Vai trò |
|---|---|
| **raw** | Dữ liệu nguyên trạng: 1 dòng = 1 sản phẩm × 1 web × 1 ngày (giữ cả JSON gốc) |
| **staging** | Làm sạch, đổi tên, ép kiểu; mỗi nguồn một model |
| **intermediate** | Gộp 5 siêu thị, loại trùng, **tách quy cách → đơn giá chuẩn** (nạp tăng dần), so với lần trước |
| **marts** | Mô hình hình sao + bảng tổng hợp cho dashboard + kết quả ghép sản phẩm |

**Tách quy cách:** mỗi web ghi một kiểu, ví dụ `Lốc 24 Lon 320ml` → 7.680ml, `Thùng 12 lô 4 hộp 180ml` → 8.640ml,
`Hộp 30 trứng` → đ/quả. Tách được 95,7–99,1% tùy siêu thị; khớp 92,3% với đơn giá Bách Hóa Xanh ghi sẵn trên web.

| Bảng marts | Dùng để |
|---|---|
| `dim_site`, `dim_category`, `dim_date`, `dim_product`, `dim_product_image` | Bảng mô tả (kèm link ảnh công khai) |
| `fct_price_daily` | Giá, giảm giá, đơn giá chuẩn của từng sản phẩm mỗi ngày |
| `mart_category_compare` | So sánh siêu thị theo 17 nhóm hàng chuẩn |
| `mart_promotion`, `mart_promo_episode` | Sản phẩm đang giảm giá, các đợt khuyến mãi |
| `mart_price_dynamics` | Nhịp độ đổi giá theo ngày |
| `mart_fnb_menu` | Menu F&B: combo / món lẻ, giá mỗi người |
| `mart_stock_status` | Còn / hết hàng từng sản phẩm mỗi ngày (Co.op, Kingfood, Lotte) |
| `mart_stock_alternatives` | Hàng hết ở một siêu thị – nơi khác còn bán cùng sản phẩm, chênh giá |
| `mart_assortment_change` | Sản phẩm mới lên kệ / ngừng bán (vắng ≥ k lần thu thập đủ: mặc định 3, Lotte 7, GO! 7, Co.op 10; BHX không tính ngừng bán) |
| `mart_product_interest` | Lượt xem mỗi ngày của sản phẩm Lotte Mart (mức độ quan tâm) |
| `mart_crawl_quality` | Chất lượng thu thập từng web |
| `mart_product_pairs`, `mart_product_match` | Ghép cùng một sản phẩm giữa các siêu thị |

---

## 7. Ghép cùng một sản phẩm giữa các siêu thị

Các siêu thị không dùng chung mã sản phẩm, nên hệ thống ghép theo **tên + quy cách**:

1. **Chia khối:** chỉ so sản phẩm cùng nhóm hàng, cùng đơn vị, cùng số gói, quy cách lệch ≤ 5%.
2. **So tên:** độ giống trigram (`pg_trgm`) trên tên đã chuẩn hóa.
3. **Chọn cặp:** giữ cặp **tốt nhất của nhau theo cả hai chiều**, độ giống ≥ 0,7.
4. **Gom nhóm:** nối các cặp thành nhóm bằng recursive CTE.
5. **Đánh giá:** đối chiếu **140 cặp gán nhãn** tay.

Kết quả (giá ngày 27/12/2026): **3.830 nhóm** có mặt ở ít nhất 2 siêu thị; **độ chính xác 87,6%**, độ thu hồi 62,3%.

---

## 8. Kiểm soát chất lượng

| Tầng | Kiểm soát |
|---|---|
| Thu thập | robots.txt; **độ phủ** = số lấy được / số web công bố |
| raw | Cảnh báo khi quá 30 giờ không có dữ liệu mới (`dbt source freshness`) |
| staging → marts | Khóa không trùng, giá > 0, giá gốc ≥ giá bán, quan hệ fact → dim; lỗi → không nạp DuckDB |
| DuckDB | Đối soát số dòng với PostgreSQL; lệch → giữ file cũ |

---

## 9. Dashboard và phân quyền

| Trang | Nội dung |
|---|---|
| Giới thiệu | Sản phẩm giảm sâu nhất của từng web (ảnh thật), thẻ 8 thương hiệu |
| Tổng quan | KPI theo ngày, thẻ từng website, khuyến mãi theo nhóm hàng |
| Phân tích từng siêu thị | Quy mô, giá so với nơi rẻ nhất còn lại, khuyến mãi, nhịp độ đổi giá |
| So sánh siêu thị | Theo nhóm hàng (đơn giá, chỉ số giá, bảng nhiệt) và đối chiếu hai siêu thị |
| So giá cùng mặt hàng | Bảng so giá cùng sản phẩm và giỏ hàng mẫu |
| Khuyến mãi | Bậc giảm giá, nhóm giảm nhiều, sản phẩm giảm sâu nhất |
| Biến động giá | Tăng / giảm theo nhóm, lịch sử giá một sản phẩm, tần suất đổi giá |
| Menu F&B | So sánh 3 chuỗi, thực đơn có ảnh, combo so với món lẻ |
| Tổng quan hàng hóa | Website nào có tín hiệu nào ngoài giá, KPI hết hàng / mới / ngừng bán / lượt xem |
| Tình trạng hết hàng | Tỉ lệ đứt hàng (tách hết hàng tạm thời / kéo dài), mới hết / có hàng trở lại (Co.op, Kingfood, Lotte); nguồn cung thay thế ở siêu thị khác và chênh lệch đơn giá |
| Sản phẩm mới & ngừng bán | Sản phẩm mới lên kệ / ngừng bán theo website, ngày, nhóm hàng |
| Mức độ quan tâm | Lượt xem mỗi ngày của sản phẩm Lotte Mart |
| Giám sát vận hành | Tỉ lệ thu thập thành công, thời gian cào, số dòng nạp |
| Tài khoản & phân quyền | Ma trận vai trò × trang |

Có giao diện sáng / tối, bấm biểu đồ để lọc (drill-down), lịch chọn ngày, tìm sản phẩm ở cả 8 web, xuất Excel.

**Vai trò** – chỉ Data Engineer thấy vận hành và tài khoản; quyền xem tách khỏi quyền xuất Excel:

| Vai trò | Dành cho | Trang được xem | Xuất Excel |
|---|---|---|---|
| `admin` | Data Engineer | Tất cả 14 trang | ✓ |
| `lanh_dao` | Ban lãnh đạo | Mọi trang phân tích | – |
| `da` / `ba` | Data / Business Analyst | Mọi trang phân tích | ✓ |
| `dinh_gia` | Định giá & thu mua | Tổng quan, từng siêu thị, so sánh, so giá, khuyến mãi, biến động, cả 4 trang hàng hóa | ✓ |
| `marketing` | Marketing | Tổng quan, từng siêu thị, khuyến mãi, biến động, menu F&B, hàng hóa (trừ hết hàng) | ✓ |
| `sales` | Kinh doanh, cửa hàng | Tổng quan, từng siêu thị, so giá, khuyến mãi, tổng quan hàng hóa, hết hàng | – |
| `tai_chinh` | Tài chính – kế toán | Tổng quan, so sánh, so giá, biến động | ✓ |
| `fnb` | Kinh doanh F&B | Tổng quan, menu F&B | ✓ |
| `viewer` | Khách xem thử | Giới thiệu, tổng quan, từng siêu thị | – |

Tài khoản khai báo trong `DASHBOARD_USERS`, mật khẩu băm PBKDF2-SHA256; tạo bằng `python dashboard/auth.py hash "<mật khẩu>"`.

---

## 10. Bot Telegram

Chỉ các chat được cấp phép (`TELEGRAM_ALLOWED_CHAT_IDS`) mới dùng được.

| Loại | Nội dung |
|---|---|
| 🔴 Cảnh báo lỗi | Task lỗi; tự chuyển thành ✅ khi chạy lại thành công |
| ⚠️ Bất thường | Danh mục sụt số sản phẩm – dấu hiệu web đổi giao diện |
| 📊 Bản tin | Độ đầy đủ dữ liệu, tăng / giảm giá, khuyến mãi mới sâu nhất |
| `/status`, `/bantin`, `/link` | Tình trạng thu thập, bản tin mới nhất, link dashboard |
| `/gia <tên>` hoặc hỏi tự nhiên | So giá một sản phẩm ở các siêu thị |

---

## 11. Cài đặt và chạy

**Yêu cầu:** Docker Desktop (≥ 8 GB RAM cho Docker).

```bash
cd elt-data-engineering-datn/docker
cp .env.example .env          # điền mật khẩu, token bot Telegram, tài khoản dashboard
docker compose up -d
```

| Giao diện | Địa chỉ |
|---|---|
| Airflow | http://localhost:8080 |
| Dashboard | http://localhost:8501 |
| Selenium / xem trình duyệt | http://localhost:4444/ui · http://localhost:7900 |
| PostgreSQL | `localhost:5433`, database `warehouse` |

Trong Airflow, bật DAG `crawl_fnb` và `maintenance_cleanup`. Link công khai (Cloudflare) tự bật cùng hệ thống; bot gửi
link mới mỗi khi đổi.

> Sửa `plugins/` thì chạy `docker compose restart airflow-scheduler`. Dừng bằng `docker compose stop`;
> **không** dùng `docker compose down -v` (xóa dữ liệu).

---

## 12. Cấu trúc thư mục

```
elt-data-engineering-datn/
├── docker/          docker-compose.yml, .env.example, Dockerfile – chạy `docker compose` tại đây
├── dags/            crawl_fnb, transform_only, maintenance_cleanup, smoke_test
├── plugins/fnb/     crawler (1 module / website), nạp dữ liệu, DuckDB, Telegram, dọn dẹp
├── dbt/             models (staging, intermediate, marts), seeds, tests
├── dashboard/       ứng dụng Streamlit (14 trang)
├── scripts/         tiện ích bổ sung dữ liệu cũ
├── tests/           kiểm thử đơn vị crawler
└── docs/            tài liệu bot Telegram
```

---

## 13. Hạn chế và hướng phát triển

**Hạn chế:**
- Chạy trên máy cá nhân: ngày máy tắt thì không có dữ liệu.
- Chuỗi dữ liệu còn ngắn (từ 03/12/2026, đủ 8 website từ 05/12/2026).
- Giá theo một kho / cửa hàng cố định; web không công bố số lượng bán.
- Kingfoodmart chưa tải đủ (~73%); ghép sản phẩm còn ~12% cặp sai.
- Cảnh báo sụt số sản phẩm cần danh mục có trung vị ≥ 20 sản phẩm, nên danh mục rất nhỏ (ví dụ "Tương, chao" của
  Bách Hóa Xanh) bị thiếu mà không có cảnh báo.

**Hướng phát triển:**
- Chạy trên máy chủ 24/7, link cố định bằng tên miền riêng.
- Cải thiện ghép sản phẩm bằng thương hiệu và học máy.
- Lấy thêm tín hiệu bán chạy (sắp xếp "bán chạy" của Co.op, Bách Hóa Xanh) khi mở rộng crawler.

---

**Tác giả:** Ngô Anh Tuấn – Khóa luận tốt nghiệp, Trường Đại học Văn Lang.

**Giấy phép:** mã nguồn phát hành theo [MIT](LICENSE). Giấy phép không áp dụng cho dữ liệu lấy từ các website
(gồm mẫu HTML thử nghiệm ngày 02/12/2026 và tên sản phẩm trong các tệp seed); dữ liệu này thuộc về các doanh nghiệp
tương ứng và chỉ dùng trong phạm vi khóa luận.

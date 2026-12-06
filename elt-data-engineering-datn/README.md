# Hệ thống ELT thu thập giá thực phẩm & đồ uống

> Đồ án tốt nghiệp – Ngô Anh Tuấn (2174802010464) · Cập nhật: **06/12/2026**
>
> Hệ thống **tự động** thu thập giá sản phẩm hằng ngày từ website siêu thị và chuỗi F&B bằng **Selenium**,
> điều phối bằng **Airflow**, lưu vào **PostgreSQL**, biến đổi theo **dbt 4 tầng**, chạy toàn bộ bằng **Docker**.

| Hạng mục | Trạng thái |
|---|---|
| Hạ tầng Docker (PostgreSQL, Airflow, Selenium) | ✅ Chạy ổn định |
| **E**xtract + **L**oad: DAG `crawl_fnb` thu thập **8 website** (5 siêu thị + 3 chuỗi F&B), 184 danh mục, **3 web song song** | ✅ Tự chạy mỗi ngày 05:05 |
| Dữ liệu raw | ✅ 4 ngày (03–06/12) – từ 05/12: **~33.000–34.000 sản phẩm/ngày**, 8 website |
| **T**ransform – dbt tầng **staging** | ✅ 9 model (mỗi nguồn 1 model) + 2 seed |
| dbt tầng **intermediate** (4 model) và **marts** (9 bảng) | ✅ Tổng **110 test đạt** + 1 cảnh báo |
| `dbt seed → run → test → docs` trong DAG | ✅ Tự chạy sau mỗi lượt nạp dữ liệu mới; DAG riêng **`transform_only`** chạy lại dbt + DuckDB không cần cào |
| Nạp DuckDB (`load_duckdb`) | ✅ Tự chạy sau `dbt_test` – 9 bảng marts → `fnb_marts.duckdb` |
| Dashboard **Streamlit** (container `elt-dashboard`) | ✅ 6 trang, biểu đồ ECharts, theme màu kem – <http://localhost:8501> |

---

## Mục lục
1. [Bài toán](#1-bài-toán)
2. [Kiến trúc tổng thể](#2-kiến-trúc-tổng-thể)
3. [Hành trình triển khai](#3-hành-trình-triển-khai)
4. [Hiện trạng chi tiết](#4-hiện-trạng-chi-tiết)
5. [Đối chiếu yêu cầu của người hướng dẫn](#5-đối-chiếu-yêu-cầu-của-người-hướng-dẫn)
6. [Việc tiếp theo](#6-việc-tiếp-theo)
7. [Hướng dẫn vận hành](#7-hướng-dẫn-vận-hành)
8. [Cấu trúc thư mục](#8-cấu-trúc-thư-mục)
9. [Thuật ngữ nhanh](#9-thuật-ngữ-nhanh)
10. [Hạn chế đã biết](#10-hạn-chế-đã-biết)

---

## 1. Bài toán

**Người dùng mục tiêu:** chủ một chuỗi bán lẻ / F&B quy mô nhỏ cần theo dõi giá thị trường để định giá và lên khuyến mãi.

**Câu hỏi hệ thống giúp trả lời** (đã có bảng ở tầng marts):
- Cùng một nhóm hàng (thịt, gia vị, đồ uống...) siêu thị nào rẻ hơn, chênh bao nhiêu (theo đơn giá đ/kg, đ/lít)?
- Mỗi ngày có bao nhiêu sản phẩm đang giảm giá, giảm sâu bao nhiêu, flash sale ra sao?
- Giá thay đổi thế nào theo ngày (tăng, giảm, bắt đầu / kết thúc khuyến mãi)?
- Chuỗi thức ăn nhanh định giá combo so với món lẻ thế nào?

**Trọng tâm kỹ thuật:** tự động hóa trọn luồng ELT – không phải khai phá dữ liệu.

---

## 2. Kiến trúc tổng thể

```mermaid
flowchart LR
    subgraph WEB["Website nguồn (8)"]
        SM["5 siêu thị<br/>Bách Hóa Xanh · Lotte Mart<br/>Co.op Online · Kingfoodmart · GO!"]
        FB["3 chuỗi F&B<br/>Lotteria · Domino's<br/>The Coffee House"]
    end
    subgraph DOCKER["Docker Compose (máy local)"]
        SEL["Selenium<br/>(3 phiên Chrome)"]
        subgraph AF["Airflow – DAG crawl_fnb"]
            C["crawl_site<br/>mở trang, cuộn,<br/>lưu HTML gốc"]
            P["parse_load_site<br/>tách sản phẩm,<br/>nạp raw"]
            T["dbt_run / dbt_test<br/>biến đổi + kiểm thử"]
        end
        HTML[("data/raw/fnb<br/>HTML gốc theo ngày")]
        subgraph PG["PostgreSQL – database warehouse"]
            RAW["raw"] --> STG["staging"] --> INT["intermediate"] --> MART["marts"]
        end
    end
    DUCK[("DuckDB")] --> DASH["Dashboard<br/>Streamlit"]
    WEB -- "HTTP qua Chrome" --> SEL
    C -- "điều khiển" --> SEL
    C --> HTML --> P --> RAW
    P --> T -. "chạy" .-> STG
    MART -- "load_duckdb" --> DUCK
```

**Luồng 5 bước** (theo định hướng của người hướng dẫn):

| # | Bước | Công cụ | Trạng thái |
|---|---|---|---|
| 1 | **Crawl** lúc 05:05, lưu HTML gốc | Airflow + Selenium | ✅ |
| 2 | **Parse + load** vào tầng raw | Airflow + Python + PostgreSQL | ✅ |
| 3 | **dbt run** – staging → intermediate → marts | dbt (task trong DAG) | ✅ |
| 4 | **dbt test** – kiểm tra chất lượng dữ liệu | dbt (task trong DAG) | ✅ |
| 5 | **Load DuckDB** → dashboard | Airflow + DuckDB → Streamlit | ✅ |

**Các container:**

| Container | Vai trò | Cổng trên máy |
|---|---|---|
| `elt-postgres` | Database `airflow` (lịch sử chạy) + `warehouse` (dữ liệu) | 5433 |
| `elt-airflow-webserver` | Giao diện Airflow | 8080 |
| `elt-airflow-scheduler` | Lập lịch, chạy task (LocalExecutor), chứa cả dbt | – |
| `elt-selenium` | Chrome điều khiển từ xa (Selenium Grid 4.54), **tối đa 3 phiên** cùng lúc | 4444, xem trình duyệt: 7900 |
| `elt-dashboard` | Dashboard Streamlit, chỉ **đọc** file DuckDB tầng marts | 8501 |
| `elt-tunnel`, `elt-tunnel-airflow` | (bật khi cần) Cloudflare Quick Tunnel – link công khai cho dashboard / Airflow (mục 7.5) | – |

**Khóa phiên bản thư viện** (không tự nâng cấp khi build lại, tránh lỗi bất ngờ): mỗi môi trường có một cặp
`requirements` (**cần** gói gì) + `constraints` (gói đó và mọi gói phụ thuộc **đúng bản nào**), chốt từ môi trường
đang chạy ổn ngày 06/12/2026 và đã kiểm tra build lại khớp 100%:

| Môi trường | Cần gói gì | Khóa phiên bản | Số gói |
|---|---|---|---|
| Airflow (scheduler, webserver) | `docker/airflow/requirements.txt` | `docker/airflow/constraints.txt` (dựa trên constraints chính thức Airflow 2.10.5 / Python 3.12) | 384 |
| dbt (virtualenv `/opt/dbt_venv`) | `docker/airflow/requirements-dbt.txt` | `docker/airflow/constraints-dbt.txt` | 56 |
| Dashboard | `docker/dashboard/requirements.txt` | `docker/dashboard/constraints.txt` | 36 |

Nâng cấp một thư viện: sửa bản trong file `constraints` tương ứng → `docker compose build` → chạy thử → commit.

**Lỗ hổng bảo mật của image dashboard** (dashboard là phần được mở ra ngoài qua Cloudflare). Có thể quét bằng Trivy:

```bash
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy image --severity HIGH,CRITICAL elt-datn-dashboard:latest
```

- Dockerfile dashboard chạy `apt-get upgrade` để cài các bản vá Debian đã phát hành (vd. openssl, libzstd).
  Muốn nhận bản vá mới thì build lại: `docker compose build --pull dashboard`.
- Gói Python: không có lỗ hổng HIGH/CRITICAL.
- Còn lại là lỗ hổng trong gói nền của Debian (util-linux, ncurses, systemd-libs, sqlite, perl-base). Debian chưa có bản vá
  (trạng thái *affected* hoặc *fix_deferred*), nên tự hết khi build lại sau khi Debian phát hành bản vá.
  Mức rủi ro thấp: container chỉ chạy Streamlit, đọc file DuckDB ở chế độ chỉ đọc (`:ro`) và không dùng các công cụ này.

---

## 3. Hành trình triển khai

| Thời gian | Giai đoạn | Kết quả |
|---|---|---|
| 04/10 | **Dựng hạ tầng** | Docker Compose: Airflow 2.10.5 + PostgreSQL 16 + dbt (venv riêng) + DuckDB; DAG `smoke_test_local_env` kiểm tra kết nối |
| 10/10 | Đề cương | Đề cương theo mẫu Khoa, tổ chức repo |
| 18/11 | **Báo cáo giữa kỳ** | Hội đồng góp ý: lấy **dữ liệu web** làm trọng tâm, trình bày cấu trúc từng web và cách xử lý khi bị chặn, tập trung **một mảng** bán lẻ |
| 19–26/11 | Khảo sát nguồn | Khảo sát 21 website (điện máy, điện thoại, siêu thị): cấu trúc trang, robots.txt, rào cản |
| 27–29/11 | Thử nghiệm mảng điện máy | Crawler `requests` cho 6 web điện máy, DAG tự chạy hằng ngày (~8.300 sản phẩm/ngày). Hình thành các cơ chế dùng lại về sau: robots.txt, nạp idempotent, nhật ký độ phủ |
| 02/12 | **Định hướng từ người hướng dẫn** | Selenium là service riêng; luồng 5 task; dbt có lineage; mảng F&B / bán lẻ thực phẩm. Thử Selenium trên 7 web được đề xuất |
| 03/12 | **Chuyển sang thực phẩm & đồ uống** | Bỏ mảng điện máy. Gộp Selenium vào hệ thống chính; viết `plugins/fnb` + DAG `crawl_fnb` (tách bước crawl / parse). Mở rộng lên **104 danh mục**, ~**11.400 dòng/ngày** |
| 04/12 | Ổn định + dbt | Danh mục lỗi được **bỏ qua** thay vì làm hỏng cả lượt chạy. Chốt **dbt 4 tầng**, hoàn thành **staging**, **intermediate** (tách quy cách → đơn giá chuẩn) và **marts** (mô hình hình sao + bảng tổng hợp). Nối `dbt seed → run → test → docs` và **nạp DuckDB** vào DAG → luồng tự động trọn từ web đến DuckDB |
| 05/12 | **Mở rộng nguồn + dashboard** | Thêm **Co.op Online, Kingfoodmart, Siêu thị GO!, Domino's, The Coffee House** → 8 website, ~33.900 dòng/ngày. Cho phép chọn **1 cửa hàng cố định** khi web bắt buộc (GO! An Lạc). Cào **3 web song song**. Dashboard **Streamlit** 6 trang (ECharts) |
| 06/12 | Tăng tốc + ổn định GO! | Không tải ảnh, bấm "Xem thêm" bền hơn (dừng sau 5 lần liền không có sản phẩm mới, mỗi lần chờ thêm 3 giây) → danh mục Sữa 25 → 11–15 phút, Đồ uống lấy đủ ~1.000 sản phẩm; giới hạn mỗi task cào 150 phút; chế độ **hiện trình duyệt** để quay demo; dọn lịch sử chạy thử / lỗi trên Airflow |

---

## 4. Hiện trạng chi tiết

### 4.1. Nguồn dữ liệu

Số liệu ngày 05/12/2026:

| Website | Loại | Danh mục | Sản phẩm/ngày | Cách lấy đủ dữ liệu | Độ phủ | Thời gian cào |
|---|---|---|---|---|---|---|
| **Co.op Online** | Siêu thị | 44 | **11.710** | Bấm "Xem thêm sản phẩm" đến đủ "(N sản phẩm)" | **100%** | ~36 phút |
| **Lotte Mart** (kho `vi-nsg`) | Siêu thị | 17 nhóm cha | ~9.100 (8.437 khác nhau) | Cuộn trang đến đủ "N sản phẩm" | **100%** | ~15 phút |
| **Kingfoodmart** | Siêu thị (cao cấp) | 13 danh mục lớn | ~6.500 | Cuộn tải tiếp (infinite scroll) | ~71% (trang ngừng tải trước khi đủ số công bố) | ~14 phút |
| **Siêu thị GO!** (GO! An Lạc) | Siêu thị (đại siêu thị) | 16 | ~4.800–5.000 | Xác nhận siêu thị, bấm "Xem thêm sản phẩm" (~10–14 sp/lần), **không tải ảnh** | Web không ghi tổng | ~60–90 phút |
| **Bách Hóa Xanh** | Siêu thị | 86 danh mục con | ~2.200 | Bấm "Xem thêm" đến hết nút | Web không ghi tổng | ~22 phút |
| **The Coffee House** | Chuỗi cà phê | 1 menu (11 nhóm) | 74 món | Trang `/order` hiện sẵn menu | – | < 1 phút |
| **Domino's Pizza** | Chuỗi pizza | 6 nhóm món | 68 món | Danh sách món có sẵn trong HTML máy chủ | – | ~1 phút |
| **Lotteria** | Chuỗi gà rán / burger | 1 menu (9 nhóm) | 67 món | Mở trang menu, cuộn hết | – | ~1 phút |

Website đã thử nhưng **không dùng**: KFC (trang trắng trong Chrome headless), WinMart và Phúc Long (robots.txt cấm
`/_next/` – đường dẫn trang cần để hiển thị; chọn địa chỉ cũng không giải quyết được), AEON eShop và McDonald's
(trả 403 – chặn truy cập tự động), MM Mega Market (robots.txt chặt).

**Vì sao cần Selenium:** HTML ban đầu của phần lớn các web **không chứa đủ giá** – dữ liệu chỉ hiện sau khi
trình duyệt chạy JavaScript (tải qua API nội bộ, bấm "Xem thêm", chọn siêu thị).

**Nguyên tắc thu thập:** đọc robots.txt trước mỗi trang và **tự chặn các request ngầm bị robots.txt cấm**
(qua Chrome DevTools); nghỉ 3 giây giữa các trang; không đăng nhập, không tạo tài khoản; không vượt CAPTCHA;
chỉ dữ liệu công khai. Khi web **bắt buộc chọn cửa hàng / địa chỉ** mới hiện giá, crawler chọn **1 cửa hàng cố
định, công khai** và ghi rõ (GO! → siêu thị **GO! An Lạc**, TP.HCM) – tương tự Lotte áp giá kho `vi-nsg`.

### 4.2. DAG `crawl_fnb`

```mermaid
flowchart LR
    A[ensure_raw_tables] --> B[list_targets] --> C["crawl_site [8]<br/>mỗi web 1 task, 3 web song song"] --> D["parse_load_site [8]"] --> E[summarize]
    D --> F{has_new_data} --> G[dbt_seed] --> H[dbt_run] --> I[dbt_test] --> J[dbt_docs_generate]
    I --> K[load_duckdb]
```

| Task | Làm gì |
|---|---|
| `ensure_raw_tables` | Tạo 2 bảng raw nếu chưa có |
| `list_targets` | Đọc `categories.yaml`, bỏ (web, danh mục) đã thu thập hôm nay → mỗi web một nhóm việc |
| `crawl_site` | Selenium mở từng danh mục, tải đủ sản phẩm, **lưu HTML gốc** ra đĩa. Tối đa **3 web cùng lúc** (mỗi web 1 trình duyệt, vẫn tuần tự từng trang và nghỉ 3 giây) |
| `parse_load_site` | Đọc HTML đã lưu → tách sản phẩm → **xóa snapshot cũ cùng ngày rồi nạp lại** (chạy lại không trùng) → ghi nhật ký. Chạy cả khi có web cào lỗi (`trigger_rule=all_done`) – một web hỏng không chặn các web khác |
| `summarize` | In bảng tổng kết và danh sách danh mục bị bỏ qua |
| `has_new_data` | Cổng vào bước Transform: lượt này có nạp thành công ít nhất 1 danh mục không? Không → bỏ qua các task dbt |
| `dbt_seed` | Nạp bảng tra cứu (nhóm danh mục, website) |
| `dbt_run` | Dựng staging → intermediate → marts (23 model, ~1–2 phút) |
| `dbt_test` | 110 test + 1 kiểm tra cảnh báo; test lỗi → task đỏ, dừng luồng (không nạp dữ liệu lỗi sang DuckDB) |
| `dbt_docs_generate` | Sinh tài liệu và sơ đồ **lineage** (`dbt/target/`) |
| `load_duckdb` | Chép 9 bảng `marts.*` sang `datawarehouse/duckdb/fnb_marts.duckdb` (giữ kiểu dữ liệu, **đối soát số dòng** từng bảng, ghi file tạm rồi mới thay file chính; bảng `_meta` ghi thời điểm chép) |

- **Lịch** `5 5-23 * * *`: chạy 05:05; các giờ sau chỉ kiểm tra, mỗi (web, danh mục) thu thập **1 lần/ngày**.
  Máy không bật 24/7 nên ngày nào bật máy là ngày đó có dữ liệu.
- **Danh mục lỗi** (trang trống, quá giờ chờ, không tách được sản phẩm) → ghi `skipped` kèm lý do, chạy tiếp,
  task vẫn xanh; thử lại ở lượt sau (tối đa 2 lần/ngày). Task chỉ đỏ khi **toàn bộ** danh mục của một web hỏng.
- **dbt chỉ chạy khi có dữ liệu mới:** các lượt kiểm tra mỗi giờ không cào gì thì `has_new_data` trả "không" và
  các task dbt hiện màu hồng (skipped). Một website hỏng toàn bộ **không** chặn dbt chạy trên dữ liệu các web còn lại.
- **Thời gian** một lượt đủ 8 web: ~1,5 giờ, phần lớn do **GO!** (~60–90 phút: mỗi lần bấm "Xem thêm" chỉ thêm
  ~10–14 sản phẩm và máy chủ GO! trả các trang sau chậm dần; API danh sách của GO! yêu cầu **chữ ký bảo mật** nên
  crawler không gọi thẳng – vẫn bấm như người dùng, chỉ bỏ tải ảnh). 7 web còn lại xong trong ~50 phút nhờ chạy song
  song. Mỗi task cào tối đa **150 phút** (quá → Airflow dừng và thử lại). Lượt chạy lúc 05:05 nên không ảnh hưởng người dùng.
- **Sửa code trong `plugins/`** phải restart scheduler (`docker compose restart airflow-scheduler`): tiến trình chạy
  task được tạo từ scheduler nên dùng bản module đã nạp sẵn.

### 4.3. Dữ liệu tầng raw (PostgreSQL, schema `raw`)

| Bảng | Mỗi dòng là | Cột chính |
|---|---|---|
| `fnb_product_snapshot` (23 cột) | 1 sản phẩm × 1 web × 1 ngày | giá bán, giá gốc, % giảm, quy cách, đơn giá web ghi, khuyến mãi, đánh giá, lượt xem, nhóm món, `category_group`, `payload` (JSON gốc) |
| `_ingestion_log` | 1 lần thu thập 1 (web, danh mục) | thời gian cào, số thẻ thấy, tổng web công bố, số dòng nạp, **độ phủ**, trạng thái, lý do lỗi |

| Ngày | Số website | Số dòng | Ghi chú |
|---|---|---|---|
| 03/12 | 3 | 11.410 | Bách Hóa Xanh, Lotte Mart, Lotteria |
| 04/12 | 3 | 11.412 | |
| 05/12 | 8 | **34.699** (33.864 sản phẩm khác nhau) | Thêm Co.op Online, Kingfoodmart, GO!, Domino's, The Coffee House |

`category_group` gom danh mục khác nhau của các web về **17 nhóm chuẩn** (thịt, thủy sản, rau củ, gia vị, gạo mì,
bánh kẹo, sữa, đồ uống...) để so sánh – ví dụ 14 danh mục gia vị của Bách Hóa Xanh ↔ 1 nhóm "Dầu ăn, gia vị" của Lotte.
Kingfoodmart chỉ có 13 danh mục lớn gộp nhiều loại → dbt xếp lại nhóm theo **danh mục con trong URL sản phẩm**
(vd. `tom-muc-cua` → thủy sản, `trung-ga` → trứng).

### 4.4. dbt – kiến trúc 4 tầng

```mermaid
flowchart LR
    subgraph RAW[raw]
        R1[(fnb_product_snapshot)]
        R2[(_ingestion_log)]
    end
    subgraph STG["staging ✅"]
        S1["stg_bhx / lotte / coop /<br/>kfm / go __products"]
        S3["stg_lotteria / dominos /<br/>tch __menu"]
        S4[stg_ingestion_log]
    end
    subgraph SEED["seeds ✅"]
        D1[seed_category_groups]
        D2[seed_sites]
    end
    subgraph INT["intermediate ✅"]
        I1[int_products_unioned]
        I2[int_products_deduped]
        I3[int_product_pack_parsed]
        I4[int_price_changes]
    end
    subgraph MART["marts ✅"]
        M1[dim_site / dim_category / dim_date]
        M0[dim_product]
        M2[fct_price_daily]
        M3[mart_category_compare]
        M4[mart_promotion]
        M5[mart_fnb_menu]
        M6[mart_crawl_quality]
    end
    R1 --> S1 & S3
    R2 --> S4
    S1 --> I1 --> I2 --> I3 --> I4
    I3 --> M0 & M2
    I4 --> M2
    M2 --> M3 & M4
    S3 --> M5
    S4 --> M6
    D1 & D2 --> M1
```

| Tầng | Vai trò | Lưu dạng | Trạng thái |
|---|---|---|---|
| **raw** | Dữ liệu nguyên trạng do Airflow nạp | bảng | ✅ |
| **staging** | Làm sạch, đổi tên, ép kiểu; mỗi nguồn 1 model, không join | view, schema `staging` | ✅ 9 model |
| **intermediate** | Logic nghiệp vụ: gộp 5 siêu thị, loại trùng, **tách quy cách từ tên → đơn giá chuẩn**, so giá với ngày trước | view, schema `intermediate` (riêng `int_product_pack_parsed` là bảng – xem dưới) | ✅ 4 model |
| **marts** | Bảng cuối cho phân tích / dashboard: dim + fact + mart chủ đề | bảng, schema `marts` | ✅ 9 bảng |

**Staging đã có:**

| Model | Điểm chính |
|---|---|
| `stg_bhx__products` | Quy cách web ghi (`Gói 200g`), đơn giá `19.300đ/kg` → số, flash sale (giới hạn mua, số suất còn lại) |
| `stg_lotte__products` | Mã vạch (có ở 99,9% sản phẩm), điểm & số đánh giá, lượt xem, mã kho |
| `stg_coop__products` | Thương hiệu, đơn vị bán (bán theo Kg → giá là đ/kg) |
| `stg_kfm__products` | Xếp lại nhóm chuẩn theo danh mục con trong URL; hàng đặt trước, suất khuyến mãi ("Đã bán 527/1.000" là suất, không phải tổng đã bán) |
| `stg_go__products` | Giá theo siêu thị GO! An Lạc, mã hàng nội bộ GO! |
| `stg_lotteria__menu`, `stg_dominos__menu`, `stg_tch__menu` | Menu 3 chuỗi F&B, cùng cấu trúc cột: nhóm món, khẩu phần / cỡ, cờ combo |
| `stg_ingestion_log` | Theo dõi chất lượng nguồn: độ phủ, thời gian cào, danh mục bị bỏ qua |

Quy ước chung: `product_key = <site>:<product_id>`; giá có hậu tố `_vnd`; không giảm giá thì `discount_pct = 0`.

**Kiểm thử staging:** mỗi sản phẩm 1 dòng/ngày/danh mục; giá không rỗng và > 0; giá gốc ≥ giá bán;
`site` chỉ 8 giá trị hợp lệ; mọi `category_group` có trong seed; nguồn raw không quá 30 giờ chưa cập nhật (`dbt source freshness`).

**Intermediate đã có:**

| Model | Điểm chính |
|---|---|
| `int_products_unioned` | Gộp 5 siêu thị về cùng cấu trúc cột (3 chuỗi F&B đi nhánh riêng) |
| `int_products_deduped` | Mỗi sản phẩm 1 dòng/ngày; ~700 sản phẩm Lotte nằm ở 2 nhóm cha được giữ danh sách nhóm |
| `int_product_pack_parsed` | **Tách quy cách → đơn giá chuẩn** đ/kg, đ/lít, đ/đơn vị (theo giá bán và giá gốc). Tách được **98,7%** (BHX) / **98,8%** (Lotte) |
| `int_price_changes` | So với lần thu thập trước của chính sản phẩm: tăng / giảm giá, bắt đầu / hết khuyến mãi |

Quy tắc tách quy cách (rút ra từ dữ liệu thực tế):

| Cách ghi | Hiểu là | Kết quả |
|---|---|---|
| `Lốc 24 Lon … 320ml`, `4 hộp 180ml` | Số bao bì **đứng trước** khối lượng → nhân | 7.680ml |
| `Hộp 272g (16 gói)` | Số bao bì **đứng sau** → khối lượng đã là tổng | 272g |
| `18G x 12 Gói`, `12 Gói x 5G` | Ghi rõ khối lượng × số lượng → ưu tiên | 216g, 60g |
| `216g (Gói 12 cái)` | Số miếng / cái bên trong → không nhân | 216g |
| `3 thùng 24 chai 500ml` | Thêm hệ số thùng / lốc | 36 lít |
| `Thùng 48x110ml`, `180ml x 4` | Số lượng × dung tích, không có chữ bao bì | 5.280ml, 720ml |
| `Hộp 30 trứng` | Tính theo quả | đ/quả |
| `Bia 1664 lon`, `Nui Số 73` | Số trong tên thương hiệu → bỏ (chỉ nhận 1–100, bỏ "số N") | 330ml, 500g |

Kiểm tra chéo với đơn giá đ/kg Bách Hóa Xanh ghi sẵn trên web: **khớp 141/154 (91,6%)** trong sai số 5%
(test `assert_bhx_unit_price_matches_web`, mức cảnh báo – phần lệch là thịt / rau bán theo khối lượng gần đúng).
Phát hiện thêm: Bách Hóa Xanh tính đơn giá lúc theo giá gốc (rau củ), lúc theo giá flash sale (thịt).

`int_product_pack_parsed` **nạp tăng dần** (incremental, `delete+insert` theo ngày): mỗi lượt chỉ tách quy cách cho
**ngày mới nhất** (tính lại cả ngày đó vì trong ngày có thể nạp lại một website) thay vì toàn bộ lịch sử – thời gian
không tăng theo số ngày dữ liệu (đo 05/12: dựng toàn bộ 147 giây, tăng dần 87 giây). Sửa quy tắc tách thì dựng lại
toàn bộ: `dbt run -s int_product_pack_parsed+ --full-refresh` hoặc DAG `transform_only` với `full_refresh = true`.

Tỉ lệ tách được quy cách (05/12): Lotte 98,8% · Bách Hóa Xanh 98,7% · GO! 96,8% · Kingfoodmart 96,3% · Co.op 95,8%.
Quy tắc bổ sung 05/12: dạng **"N x dung tích" không có chữ bao bì** (`thùng 48x110ml`, `180ml x 4`) – trước đó chỉ đọc
110ml, làm đơn giá sữa tươi Co.op bị đội ~48 lần.

**Marts đã có** (mô hình hình sao + bảng tổng hợp sẵn cho dashboard):

| Bảng | Mỗi dòng là | Dùng để |
|---|---|---|
| `dim_site`, `dim_category`, `dim_date` | web / nhóm danh mục / ngày | Bảng mô tả; `dim_date.has_data` cho biết ngày đó có thu thập |
| `dim_product` | 1 sản phẩm siêu thị | Thuộc tính mới nhất, quy cách, ngày xuất hiện đầu / cuối, `is_active` |
| `fct_price_daily` | sản phẩm × ngày | Giá, giảm giá, đơn giá chuẩn, biến động so với lần trước |
| `mart_category_compare` | ngày × siêu thị × nhóm | Số sản phẩm, % đang giảm giá, đơn giá **trung vị** đ/kg, đ/lít, số sản phẩm đổi giá |
| `mart_promotion` | ngày × sản phẩm đang giảm | Mức giảm, bậc giảm, ngày bắt đầu đợt, số lần thu thập liên tiếp còn giảm |
| `mart_fnb_menu` | ngày × món (3 chuỗi F&B) | Combo / món lẻ, khẩu phần, giá mỗi người, biến động giá |
| `mart_crawl_quality` | ngày × web | Danh mục thành công / bỏ qua / lỗi, số dòng nạp, độ phủ, thời gian cào |

Ví dụ số liệu ngày 04/12: thịt – Bách Hóa Xanh trung vị **101.000đ/kg** (73% sản phẩm đang giảm giá), Lotte Mart
**225.000đ/kg** (15%); rau củ – 40.000đ/kg so với 119.000đ/kg.

**Kiểm thử – `dbt test` toàn bộ (05/12): 110 test đạt + 1 cảnh báo.** Riêng intermediate: 7 test + 1 kiểm tra chéo (cảnh báo);
marts: 28 test (khóa không trùng, quan hệ fact → dim, giá gốc ≥ giá bán, số sản phẩm giảm giá ≤ tổng...).

### 4.5. Một lượt chạy đầy đủ diễn ra thế nào

Ví dụ lượt 05:05 sáng, máy bật, chưa có dữ liệu hôm nay:

| # | Task | Việc xảy ra | Thời gian (đo thực tế) |
|---|---|---|---|
| 1 | `ensure_raw_tables`, `list_targets` | Tạo bảng raw nếu thiếu; lập danh sách 184 (web, danh mục) cần thu thập | vài giây |
| 2 | `crawl_site` × 8 | 3 web song song: Selenium mở trang, cuộn / bấm "Xem thêm", lưu HTML gốc | ~1–1,5 giờ (GO! lâu nhất) |
| 3 | `parse_load_site` × 8 | Tách sản phẩm từ HTML, nạp `raw.fnb_product_snapshot`, ghi `_ingestion_log` | vài giây / web |
| 4 | `has_new_data` | Có ≥ 1 danh mục nạp thành công → cho đi tiếp | < 1 giây |
| 5 | `dbt_seed` → `dbt_run` | Dựng lại 23 model: staging → intermediate → marts | ~1–2 phút |
| 6 | `dbt_test` | 110 test + 1 cảnh báo | ~30 giây |
| 7 | `dbt_docs_generate` ‖ `load_duckdb` | Sinh tài liệu lineage; chép 9 bảng marts sang `fnb_marts.duckdb` | ~20 giây / ~10 giây |

Các lượt 06:05 → 23:05: `list_targets` thấy hôm nay đã đủ → toàn bộ task phía sau **skipped**, không cào, không chạy dbt.
Nếu lượt 05:05 có danh mục bị bỏ qua, lượt sau chỉ cào lại đúng các danh mục đó rồi chạy lại dbt + DuckDB.

### 4.6. Kiểm soát chất lượng dữ liệu qua từng tầng

| Tầng | Kiểm soát | Khi vi phạm |
|---|---|---|
| Thu thập | robots.txt (cả request ngầm), nghỉ giữa trang; **độ phủ** = lấy được / web công bố (Lotte, Co.op, Kingfoodmart) | Trang bị cấm → không mở; độ phủ ghi vào nhật ký |
| Parse → raw | Đối soát số sản phẩm tách được = số dòng nạp; nạp trong 1 transaction, xóa snapshot cùng ngày trước | Danh mục đó `skipped` (có lý do), thử lại lượt sau; cả web hỏng → task đỏ |
| raw (dbt source) | `dbt source freshness`: raw không quá 30 giờ (cảnh báo) / 72 giờ (lỗi) chưa cập nhật | Báo khi pipeline ngừng nạp |
| staging | Khóa không trùng, giá > 0, giá gốc ≥ giá bán, `site` hợp lệ, `category_group` có trong seed | `dbt_test` đỏ → **không** nạp DuckDB |
| intermediate | 1 dòng / sản phẩm / ngày; đơn giá chuẩn > 0; **kiểm tra chéo** đơn giá tự tính với đơn giá web ghi | Lỗi → dừng; kiểm tra chéo chỉ cảnh báo |
| marts | Khóa fact / dim, quan hệ fact → dim, ràng buộc logic (số giảm giá ≤ tổng, ngày bắt đầu khuyến mãi ≤ hôm nay) | `dbt_test` đỏ → **không** nạp DuckDB |
| DuckDB | Đối soát số dòng từng bảng PostgreSQL ↔ DuckDB; ghi file tạm rồi mới thay | Lệch → task đỏ, file cũ giữ nguyên |
| Theo dõi | `mart_crawl_quality`: tỉ lệ danh mục thành công, độ phủ, thời gian cào mỗi ngày | Dùng cho dashboard theo dõi pipeline |

---

## 5. Đối chiếu yêu cầu của người hướng dẫn

| Yêu cầu (trao đổi 02/12) | Trạng thái | Hiện tại |
|---|---|---|
| Tự động hóa luồng ELT trên Docker, điều phối bằng Airflow | ✅ | 5 container, DAG chạy theo lịch |
| Selenium là service riêng | ✅ | Container `elt-selenium` |
| Mảng F&B / bán lẻ, người dùng là chuỗi nhỏ | ✅ | Siêu thị thực phẩm + chuỗi thức ăn nhanh |
| Task 1: crawl lúc 5–6h sáng | ✅ | 05:05 |
| Task 2: parse dữ liệu thô → load database | ✅ | HTML gốc → `raw.fnb_product_snapshot` |
| Dữ liệu nhiều, đều đặn | ✅ | 8 website, ~33.900 sản phẩm/ngày; cần tích lũy thêm ngày cho phân tích biến động |
| Nhiều trường để dựng nhiều bảng, nhiều chỉ số | 🟡 | 23 cột; chưa có số lượng đã bán |
| Task 3: `dbt run`, model có lineage | ✅ | Task `dbt_run` (23 model) + `dbt_docs_generate` (sơ đồ lineage) |
| Task 4: `dbt test` | ✅ | Task `dbt_test`: 110 test + 1 cảnh báo |
| Task 5: load DuckDB → dashboard | ✅ | Task `load_duckdb` + dashboard Streamlit (6 trang) |
| Giả lập đăng nhập tài khoản cá nhân | ⛔ Không làm | Chỉ lấy dữ liệu công khai |

---

## 6. Việc tiếp theo

| Thời gian | Việc |
|---|---|
| 04/12 ✅ | dbt **intermediate** + **marts** |
| 04/12 ✅ | Nối `dbt seed → run → test → docs` vào DAG |
| 04/12 ✅ | Nạp DuckDB (task `load_duckdb`) |
| Từ 05/12 | Để DAG **bật** – mỗi ngày bật máy là thêm một ngày dữ liệu (biến động giá cần nhiều ngày) |
| 05/12 ✅ | Sơ đồ lineage `dbt docs` dạng file tĩnh (mục 7.5) |
| 05/12 ✅ | Dashboard Streamlit 6 trang (ECharts, theme warm-editorial) |
| 05/12 ✅ | Thêm 5 nguồn (Co.op Online, Kingfoodmart, GO!, Domino's, The Coffee House); cào 3 web song song |
| 05/12 ✅ | DAG `transform_only`; dbt nạp tăng dần; bộ query khám phá `sql/kham_pha_du_lieu.sql`; dashboard: tìm sản phẩm ở mọi siêu thị, so sánh các chuỗi F&B |
| 06–08/12 | Tăng tốc GO! (cào theo danh mục con); hoàn thiện dashboard theo góp ý |
| 07–13/12 | Viết và nộp **bản nháp** |
| 21–27/12 | Bảo vệ (lúc đó có ~3 tuần dữ liệu theo ngày) |

---

## 7. Hướng dẫn vận hành

### 7.1. Khởi động / tắt
```powershell
cd D:\kltn\elt-data-engineering-datn
docker compose up -d      # lần đầu build image vài phút
docker compose ps         # 5 container Up: postgres, airflow-scheduler, airflow-webserver, selenium, dashboard
docker compose stop       # tắt (hoặc tắt máy) – KHÔNG dùng "docker compose down -v" (xóa sạch dữ liệu)
```
Airflow: <http://localhost:8080> – tài khoản `AIRFLOW_ADMIN_USER` / `AIRFLOW_ADMIN_PASSWORD` trong `.env`.

### 7.2. Đọc giao diện Airflow
| Màu ô | Nghĩa |
|---|---|
| Xanh lá | Thành công |
| Hồng (skipped) | Bỏ qua vì hôm nay đã đủ dữ liệu / không có dữ liệu mới nên không chạy dbt – **bình thường** |
| Nâu nhạt (scheduled) | Đang chờ (đã có 3 web đang cào, web khác xếp hàng) |
| Vàng (up_for_retry) | Lỗi, đang chờ thử lại sau 5 phút |
| Đỏ / cam | Lỗi / task phía trước lỗi |

Theo dõi tiến độ: bấm ô `crawl_site` → **Mapped Tasks** → chọn web → **Logs** (mỗi danh mục xong có 1 dòng `[OK]`).
Một task có thể có nhiều lần thử (*attempt*) – xem log của lần thử có số lớn nhất.
Chạy tay: nút ▶ → *Trigger DAG w/ config*: để trống = tất cả; ô `sites` / `categories` mỗi dòng một giá trị;
bật `force` để thu thập lại dù hôm nay đã có.

**Quay demo (xem trình duyệt tự cào):** Trigger w/ config, bật `show_browser` (nên chọn 1 website ở `sites`, kèm
`force`) → mở <http://localhost:7900>, mật khẩu `secret` (mặc định của image Selenium, chỉ mở trên máy này) → thấy Chrome
tự mở trang, cuộn, bấm "Xem thêm". Bình thường Chrome chạy ẩn (headless) nên cửa sổ VNC trống. Trang
<http://localhost:4444/ui> (Selenium Grid) cho biết đang có bao nhiêu trình duyệt chạy (tối đa 3).

> Sau khi sửa code trong `plugins/` **phải** `docker compose restart airflow-scheduler` trước lượt chạy kế tiếp –
> nếu không, DAG (đọc lại ngay) và code crawler (scheduler còn giữ bản cũ) lệch nhau và mọi task cào đều lỗi
> (đã xảy ra sáng 06/12).

> DAG đang **tắt** thì các task còn lại của lượt đang chạy dở cũng **dừng** – bật lại để chạy tiếp.

### 7.3. Xem dữ liệu (DBeaver)
Kết nối PostgreSQL: `localhost:5433`, database `warehouse`, user / mật khẩu `WAREHOUSE_USER` / `WAREHOUSE_PASSWORD` trong `.env`.
```sql
select snapshot_date, site, count(*) from raw.fnb_product_snapshot group by 1, 2 order by 1, 2;   -- số dòng theo ngày, web
select * from staging.stg_lotte__products order by view_count desc nulls last limit 50;          -- xem tầng staging
select * from marts.mart_category_compare order by snapshot_date desc, sort_order, site;          -- so sánh siêu thị theo nhóm
select site, category, status, coverage_pct, error from raw._ingestion_log
where snapshot_date = current_date order by finished_at desc;                                      -- nhật ký hôm nay
```
**Bộ query soạn sẵn:** mở file [`sql/kham_pha_du_lieu.sql`](sql/kham_pha_du_lieu.sql) trong DBeaver – 36 câu chia theo tầng
(tổng quan kho, raw, nhật ký thu thập, staging, intermediate, marts, kiểm tra chất lượng), đủ 8 website, "mới nhất"
tính theo từng website; đặt con trỏ vào câu rồi Ctrl+Enter. Chỉ có SELECT, không sửa dữ liệu.

**File DuckDB** (`datawarehouse/duckdb/fnb_marts.duckdb`): DBeaver → New Connection → DuckDB → chọn file, bật **Read-only**.
Nhớ **ngắt kết nối** sau khi xem: file đang mở thì `load_duckdb` không thay được (task tự thử lại 3 lần, cách 30 giây).

DBeaver chỉ tải 200 dòng đầu – bấm `200+` ở thanh dưới để đếm tổng.

### 7.4. Dashboard (Streamlit)
Mở <http://localhost:8501> (container `elt-dashboard` chạy cùng `docker compose up -d`).

| Trang (`dashboard/app_pages/`) | Bảng marts | Nội dung |
|---|---|---|
| Tổng quan | `fct_price_daily`, `mart_category_compare`, `mart_promotion` | Thẻ KPI có xu hướng theo ngày, thẻ từng website, số sản phẩm theo nhóm, donut bậc giảm giá, **bản đồ nhiệt** % khuyến mãi nhóm × siêu thị |
| So sánh siêu thị | `mart_category_compare`, `fct_price_daily` | Chọn chỉ số (đ/kg, đ/lít, % giảm…); siêu thị rẻ / đắt nhất ở nhiều nhóm nhất; **chỉ số giá** (100 = mức giữa) theo nhóm × siêu thị; ô **tìm sản phẩm ở mọi siêu thị** (so đơn giá chuẩn, chỉ ra nơi rẻ nhất) |
| Khuyến mãi | `mart_promotion` | Lọc siêu thị / nhóm hàng (lưu vào URL); donut bậc giảm; nhóm khuyến mãi nhiều nhất; 50 sản phẩm giảm sâu nhất kèm link |
| Biến động giá | `fct_price_daily` | Tăng / giảm theo nhóm (2 chiều), phân bố mức thay đổi, thay đổi lớn nhất, **lịch sử giá** một sản phẩm |
| Menu F&B | `mart_fnb_menu` | **So sánh 3 chuỗi** (số món, giá giữa món lẻ / combo); theo từng chuỗi: khoảng giá theo nhóm món, combo / món lẻ, giá mỗi người |
| Chất lượng pipeline | `mart_crawl_quality` | **Đồng hồ** tỉ lệ danh mục thành công mỗi web, số dòng nạp và thời gian cào theo ngày |

Thiết kế theo hướng dẫn chính thức đi kèm Streamlit 1.68: `st.navigation` + mỗi trang 1 file, biểu đồ `st.echarts_chart`,
thẻ `st.metric(border=True, chart_data=...)`, theme mẫu **warm-editorial** (nền kem, có chế độ tối) trong
`dashboard/.streamlit/config.toml`.

- **Tự cập nhật:** dashboard đọc file DuckDB ở chế độ chỉ đọc, mở rồi đóng ngay (không giữ khóa file); dữ liệu được
  cache theo thời điểm sửa file → sau khi DAG chạy `load_duckdb`, tải lại trang là thấy số liệu mới.
- **Sửa giao diện:** code trong `dashboard/` được mount vào container, lưu file trang là tự tải lại; sửa
  `ui.py` / `data.py` / theme thì `docker restart elt-dashboard`.
- **So sánh đủ các website:** ô chọn dữ liệu mặc định **"Mới nhất của mỗi siêu thị"** – mỗi web lấy lần thu thập
  mới nhất của chính nó (hôm nay có web chưa tới lượt cào vẫn so sánh được); vẫn chọn được một ngày cụ thể.
- **Màu cố định theo website** trên mọi trang: Bách Hóa Xanh xanh ngọc, Lotte Mart đỏ gạch, Co.op Online xanh dương,
  Kingfoodmart hồng sẫm, GO! xanh lá; Lotteria chàm, Domino's vàng đất, The Coffee House tím (đã kiểm tra phân biệt
  được với người mù màu, nền sáng và tối). Tăng giá đỏ / giảm giá xanh lá, luôn kèm nhãn.

### 7.5. Link công khai (Cloudflare Quick Tunnel)
Cho người ngoài (giảng viên, hội đồng) xem dashboard và Airflow qua internet **mà không mở cổng mạng**: container
`cloudflared` nối RA Cloudflare và nhận link `https://<ngẫu-nhiên>.trycloudflare.com`. Không cần tài khoản Cloudflare.
Chỉ chạy khi bật rõ ràng (profile `public`), không tự chạy cùng `docker compose up -d`.

```powershell
docker compose --profile public up -d tunnel tunnel-airflow        # bật 2 link (dashboard, Airflow)
docker logs elt-tunnel 2>&1 | findstr trycloudflare                # link dashboard
docker logs elt-tunnel-airflow 2>&1 | findstr trycloudflare        # link Airflow
docker compose stop tunnel tunnel-airflow                          # tắt link
```

**Link đang dùng** (tạo ngày 06/12/2026 – chỉ mở được khi máy chạy project đang bật và tunnel chưa bị khởi động lại):

| | Link | Đăng nhập | Quyền |
|---|---|---|---|
| Dashboard | https://remark-collaborative-roger-map.trycloudflare.com | không | chỉ xem |
| Airflow | https://remaining-vote-watch-blonde.trycloudflare.com | tài khoản riêng cho người ngoài (gửi riêng, không ghi ở đây), vai trò **User** | xem DAG, lịch sử, log; bật/tắt, chạy (Trigger), Clear task. **Không** vào Admin (Connections, Variables, tài khoản) |

Khi bật lại tunnel, lấy link mới bằng 2 lệnh `docker logs` ở trên rồi cập nhật bảng này.

- Link **đổi mỗi lần bật lại** và chỉ sống khi máy đang bật. Dịch vụ miễn phí có giới hạn số lần xin link: gặp lỗi
  429 thì đợi vài phút rồi bật lại (container không tự khởi động lại để tránh xin dồn dập).
- Webserver bật `AIRFLOW__WEBSERVER__ENABLE_PROXY_FIX` để đăng nhập / chuyển trang đúng qua HTTPS của Cloudflare.
- Không đưa tài khoản admin ra ngoài. Tạo / đổi mật khẩu tài khoản người ngoài:
  `docker exec elt-airflow-scheduler airflow users create --username <tên> --password <mật khẩu> --role User --firstname Khach --lastname Ngoai --email <email>`
  (đổi mật khẩu: giao diện Airflow bằng tài khoản admin → Security → List Users).
- Link cố định (tên miền riêng) + lớp đăng nhập Cloudflare Access: cần tài khoản Cloudflare và một tên miền – chưa làm.

### 7.6. Chạy dbt
```powershell
docker exec elt-airflow-scheduler bash -c "cd /opt/airflow/dbt && dbt deps && dbt seed && dbt run && dbt test"
docker exec elt-airflow-scheduler bash -c "cd /opt/airflow/dbt && dbt source freshness"
```
Bình thường **không cần** chạy tay: DAG tự chạy dbt sau mỗi lượt nạp dữ liệu mới. Chạy tay khi sửa model và muốn xem
kết quả ngay. `dbt deps` phải chạy lại sau mỗi lần container khởi động lại (thư viện `dbt_utils` cài vào thư mục tạm;
trong DAG đã tự kiểm tra và cài khi thiếu).

Chạy một phần: `dbt run -s marts` (một tầng), `dbt run -s int_product_pack_parsed+` (một model và mọi model phía sau),
`dbt test -s mart_promotion` (test của một model).

**DAG `transform_only`** (không có lịch, bấm ▶ để chạy): `dbt_seed → dbt_run → dbt_test → dbt_docs_generate ‖ load_duckdb`,
không cào website. Tham số: `full_refresh` (dựng lại toàn bộ model nạp tăng dần), `select` (chỉ chạy một phần, cú pháp dbt).

Chạy lại mà **không cào lại**:

| Muốn | Cách |
|---|---|
| Chỉ cào phần còn thiếu hôm nay | Trigger bình thường (không bật `force`) – (web, danh mục) đã có trong ngày tự bỏ qua |
| Chỉ cào 1 web / vài danh mục | Trigger w/ config: điền `sites` / `categories` |
| Parse lại từ HTML đã lưu (sửa parser) | Bấm ô `parse_load_site` → **Clear** kèm *Downstream* |
| Chỉ chạy lại dbt + DuckDB | DAG **`transform_only`** → ▶ (hoặc bấm ô `dbt_seed` của lượt `crawl_fnb` → **Clear** kèm *Downstream*) |

**Sơ đồ lineage:** mỗi lượt DAG tự sinh file `dbt/target/static_index.html` (`dbt docs generate --static`) – mở bằng
trình duyệt → nút **View Lineage Graph** (góc dưới phải).

### 7.7. Thêm danh mục / website
- **Danh mục:** thêm một dòng `{code, slug, group}` vào `plugins/fnb/categories.yaml`.
- **Website:** thêm module trong `plugins/fnb/` (có `SITE`, `ORIGIN`, `page_url`, `crawl`, `parse`), đăng ký trong `registry.py`.
- **Model dbt:** thêm `stg_<web>__products.sql` (hoặc `__menu` cho chuỗi F&B), nối vào `int_products_unioned`
  (hoặc `mart_fnb_menu`), thêm web vào `seed_sites.csv` và danh sách hợp lệ trong `_sources.yml`; thêm màu trong `dashboard/ui.py`.
- Sau khi sửa code trong `plugins/`: `docker compose restart airflow-scheduler` (không có task nào đang chạy).

---

## 8. Cấu trúc thư mục

```
elt-data-engineering-datn/
├── docker-compose.yml             định nghĩa 7 service (lệnh `docker compose ...` chạy ở thư mục này)
├── .env.example                   mẫu biến môi trường → copy thành .env (không commit, chứa mật khẩu)
├── README.md
│
├── docker/                        mọi thứ để BUILD / cấu hình container
│   ├── airflow/
│   │   ├── Dockerfile             image Airflow 2.10.5 + dbt (virtualenv riêng)
│   │   ├── requirements.txt       cần gói gì (Airflow)      ┐ cặp requirements + constraints:
│   │   ├── constraints.txt        khóa đúng phiên bản       ┘ build lại luôn ra đúng bản
│   │   ├── requirements-dbt.txt   cần gói gì (dbt)
│   │   └── constraints-dbt.txt    khóa đúng phiên bản (dbt)
│   ├── dashboard/
│   │   ├── Dockerfile             image Streamlit
│   │   ├── requirements.txt
│   │   └── constraints.txt
│   └── postgres/init/             script tạo database `warehouse` lần đầu khởi động PostgreSQL
│
├── dags/                          DAG Airflow
│   ├── dag_crawl_fnb.py           DAG chính: crawl → parse/load → dbt seed/run/test/docs → DuckDB
│   ├── dag_transform_only.py      chỉ dbt + DuckDB (không cào) – chạy tay
│   └── dag_smoke_test.py          kiểm tra môi trường – chạy tay
├── plugins/fnb/                   crawler (Selenium) – Airflow tự nạp code trong plugins/
│   ├── base.py                    khuôn dữ liệu, robots.txt, điều khiển Selenium
│   ├── bachhoaxanh.py, lottemart.py, cooponline.py, kingfoodmart.py, sieuthigo.py
│   ├── lotteria.py, dominos.py, thecoffeehouse.py   mỗi web: crawl() + parse()
│   ├── categories.yaml            web nào – danh mục nào – nhóm chuẩn nào
│   ├── storage.py                 lưu / đọc HTML gốc
│   ├── warehouse.py               tạo bảng raw, nạp dữ liệu, ghi nhật ký
│   ├── replica.py                 chép tầng marts sang DuckDB
│   └── registry.py                tên web → module
├── dbt/                           biến đổi 4 tầng
│   ├── models/staging/            9 model + _sources.yml + _staging.yml (test)
│   ├── models/intermediate/       4 model + _intermediate.yml
│   ├── models/marts/              9 bảng + _marts.yml
│   ├── tests/                     test kiểm tra chéo đơn giá với web
│   ├── seeds/                     seed_category_groups.csv, seed_sites.csv
│   └── dbt_project.yml, profiles.yml
├── dashboard/                     code Streamlit: streamlit_app.py, app_pages/ (6 trang), ui.py, data.py, .streamlit/
├── sql/kham_pha_du_lieu.sql       36 query khám phá dữ liệu theo tầng (mở bằng DBeaver)
│
├── data/                          (không commit) raw/fnb/ HTML gốc theo ngày
├── datawarehouse/duckdb/          (không commit) fnb_marts.duckdb – bản sao tầng marts cho dashboard
├── logs/                          (không commit) log Airflow
└── keys/                          (không commit) khóa dịch vụ (nếu dùng)
```

---

## 9. Thuật ngữ nhanh

| Thuật ngữ | Giải thích ngắn |
|---|---|
| **ELT** | Extract (lấy) → Load (nạp nguyên trạng) → Transform (biến đổi trong database). Khác ETL ở chỗ biến đổi **sau** khi nạp, nên dữ liệu gốc luôn còn |
| **DAG** | Một luồng công việc trong Airflow: các task nối theo thứ tự + lịch chạy |
| **Task / mapped task** | Một bước trong DAG. `crawl_site [8]` = một task được nhân thành 8 bản, mỗi web một bản |
| **Snapshot** | Ảnh chụp giá của một ngày. Mỗi ngày một snapshot → so sánh được theo thời gian |
| **Idempotent** | Chạy lại nhiều lần cho cùng kết quả, không trùng dữ liệu (xóa snapshot cùng ngày rồi nạp lại) |
| **Độ phủ** | Số sản phẩm lấy được / tổng số website công bố |
| **Headless browser** | Chrome chạy không giao diện, do Selenium điều khiển |
| **robots.txt** | File website công bố đường dẫn nào không cho máy tự động truy cập |
| **dbt model** | Một câu `select` → dbt tạo thành view/bảng |
| **source() / ref()** | Cách model trỏ tới bảng raw / model khác → dbt tự biết thứ tự chạy và vẽ **lineage** |
| **Seed** | Bảng tra cứu nhỏ quản lý bằng file CSV (ví dụ danh sách 17 nhóm danh mục) |
| **dbt test** | Kiểm tra dữ liệu tự động: không trùng, không rỗng, giá > 0, quan hệ giữa các bảng... |
| **Lineage** | Sơ đồ bảng nào được tạo từ bảng nào (upstream / downstream) |
| **Mô hình hình sao** | Một bảng **fact** (sự kiện, ví dụ giá mỗi sản phẩm mỗi ngày) ở giữa, nối tới các bảng **dim** (mô tả: sản phẩm, web, nhóm, ngày) |
| **Đơn giá chuẩn** | Giá quy về cùng đơn vị (đ/kg, đ/lít, đ/đơn vị) để so sánh sản phẩm khác quy cách |
| **Trung vị** | Giá trị đứng giữa khi xếp thứ tự; ít bị kéo lệch bởi vài sản phẩm quá đắt / quá rẻ so với trung bình |
| **Short-circuit** | Task "cổng": trả về *không* thì toàn bộ task phía sau được bỏ qua (`has_new_data`) |
| **DuckDB** | Database dạng một file, đọc phân tích rất nhanh, không cần máy chủ – nguồn đọc cho dashboard, tách khỏi PostgreSQL |

---

## 10. Hạn chế đã biết

- **Mới có 3 ngày dữ liệu** (5 nguồn mới chỉ từ 05/12); ngày máy tắt không lấy bù được (web chỉ hiển thị giá hiện tại).
- **Không có số lượng đã bán** ở các web; Lotte có lượt xem và đánh giá (mức độ quan tâm).
- **Giá theo khu vực:** Lotte áp giá kho `vi-nsg`, GO! áp giá siêu thị GO! An Lạc; Bách Hóa Xanh, Co.op Online,
  Kingfoodmart là giá mặc định của web (chưa chọn địa chỉ giao).
- **GO! chậm** (~60–90 phút/lượt): web không có danh mục con, mỗi lần bấm "Xem thêm" chỉ thêm ~10–14 sản phẩm và
  máy chủ trả trang sau chậm dần; API danh sách cần chữ ký bảo mật nên không gọi trực tiếp. Số sản phẩm mỗi ngày có
  thể dao động nếu máy chủ GO! chậm bất thường.
- **Kingfoodmart độ phủ ~71%**: trang ngừng tải tiếp trước khi đủ số sản phẩm web công bố.
- **Tách quy cách chưa trọn:** ~1,2% sản phẩm không có khối lượng trong tên / quy cách, hoặc ghi kiểu hiếm (`Lot 100 Gói 150G`).
- **Chưa ghép được cùng một sản phẩm giữa các siêu thị:** mỗi web một kiểu mã, tên ghi khác nhau → hiện so theo nhóm, dùng đơn giá trung vị.
- Tên món Lotteria hiển thị không dấu / tiếng Anh theo đúng website.
- **File DuckDB đang được mở** (ví dụ DBeaver) thì `load_duckdb` không thay được file → task thử lại rồi báo đỏ.
- **Tách quy cách** chưa trọn ~1–4% mỗi siêu thị; kiểm tra chéo với đơn giá web ghi sẵn mới có ở Bách Hóa Xanh.

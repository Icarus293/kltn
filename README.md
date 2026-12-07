# Hệ thống ELT thu thập và phân tích giá thực phẩm & đồ uống

> Đồ án tốt nghiệp – **Ngô Anh Tuấn** · Ngành Công nghệ dữ liệu · GVHD: ThS. Nguyễn Thái Anh

Hệ thống **tự động thu thập giá sản phẩm mỗi ngày** từ website của 5 siêu thị và 3 chuỗi F&B tại Việt Nam, lưu trữ
và biến đổi theo mô hình **ELT**, rồi hiển thị trên **dashboard** để so sánh giá giữa các siêu thị, theo dõi khuyến
mãi và biến động giá. Toàn bộ chạy bằng **Docker Compose**, điều phối bằng **Apache Airflow** – từ website đến
dashboard không cần thao tác tay.

| Chỉ số | Giá trị |
|---|---|
| Nguồn dữ liệu | **8 website** (5 siêu thị + 3 chuỗi F&B), 184 danh mục |
| Khối lượng | ~**33.600 sản phẩm/ngày** |
| Biến đổi | dbt 4 tầng, **23 model**, 2 seed |
| Kiểm tra chất lượng | **111 kiểm tra** tự động (110 test bắt buộc + 1 cảnh báo) |
| Dashboard | Streamlit, **6 trang** |

---

## Mục lục
1. [Bài toán](#1-bài-toán)
2. [Kiến trúc](#2-kiến-trúc)
3. [Công nghệ](#3-công-nghệ)
4. [Nguồn dữ liệu](#4-nguồn-dữ-liệu)
5. [Luồng xử lý trên Airflow](#5-luồng-xử-lý-trên-airflow)
6. [Mô hình dữ liệu với dbt](#6-mô-hình-dữ-liệu-với-dbt)
7. [Kiểm soát chất lượng dữ liệu](#7-kiểm-soát-chất-lượng-dữ-liệu)
8. [Dashboard](#8-dashboard)
9. [Cài đặt và chạy](#9-cài-đặt-và-chạy)
10. [Cấu trúc thư mục](#10-cấu-trúc-thư-mục)
11. [Hạn chế và hướng phát triển](#11-hạn-chế-và-hướng-phát-triển)

---

## 1. Bài toán

**Người dùng mục tiêu:** chủ một chuỗi bán lẻ / F&B quy mô nhỏ cần theo dõi giá thị trường để định giá và lên
chương trình khuyến mãi.

**Câu hỏi hệ thống trả lời được:**
- Cùng một nhóm hàng (thịt, gia vị, sữa, đồ uống...), siêu thị nào rẻ hơn và chênh bao nhiêu – tính theo **đơn giá
  chuẩn** đ/kg, đ/lít?
- Mỗi ngày có bao nhiêu sản phẩm đang giảm giá, giảm sâu bao nhiêu?
- Giá thay đổi thế nào theo ngày: tăng, giảm, bắt đầu / kết thúc khuyến mãi?
- Các chuỗi thức ăn nhanh định giá combo so với món lẻ thế nào?

**Trọng tâm kỹ thuật:** tự động hóa trọn luồng ELT, thu thập dữ liệu web có trách nhiệm và kiểm soát chất lượng dữ
liệu qua từng tầng.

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
        DASH["Dashboard<br/>Streamlit"]
    end
    WEB -- "HTTP qua Chrome" --> SEL
    C -- "điều khiển" --> SEL
    C --> HTML --> P --> RAW
    T -. "chạy" .-> STG
    MART --> L --> DUCK --> DASH
```

**Luồng 5 bước**, tự chạy lúc 05:05 mỗi ngày:

| # | Bước | Công cụ |
|---|---|---|
| 1 | **Extract:** mở trang web, tải đủ sản phẩm, lưu HTML gốc | Airflow + Selenium |
| 2 | **Load:** tách sản phẩm từ HTML, nạp nguyên trạng vào tầng raw | Python + PostgreSQL |
| 3 | **Transform:** staging → intermediate → marts | dbt |
| 4 | **Test:** kiểm tra chất lượng dữ liệu; lỗi thì dừng, không đẩy dữ liệu sai ra dashboard | dbt test |
| 5 | **Serve:** chép tầng marts sang DuckDB cho dashboard | DuckDB + Streamlit |

Tách riêng bước lưu HTML gốc và bước tách dữ liệu giúp **parse lại** khi sửa parser mà không phải cào lại website.

**Các container:**

| Container | Vai trò | Cổng |
|---|---|---|
| `elt-postgres` | PostgreSQL 16: database `airflow` (metadata) + `warehouse` (dữ liệu) | 5433 |
| `elt-airflow-webserver` | Giao diện Airflow | 8080 |
| `elt-airflow-scheduler` | Lập lịch và chạy task (LocalExecutor), chứa cả dbt | – |
| `elt-selenium` | Chrome điều khiển từ xa, tối đa 3 phiên cùng lúc | 4444, 7900 (xem trình duyệt) |
| `elt-dashboard` | Dashboard Streamlit, chỉ đọc file DuckDB | 8501 |
| `elt-tunnel`, `elt-tunnel-airflow` | (tùy chọn) link công khai qua Cloudflare Quick Tunnel | – |

---

## 3. Công nghệ

| Thành phần | Công nghệ | Ghi chú |
|---|---|---|
| Điều phối | Apache Airflow 2.10.5 (Python 3.12) | TaskFlow API, dynamic task mapping |
| Thu thập | Selenium Grid 4 – Chrome headless | Chrome DevTools để chặn request bị robots.txt cấm |
| Kho dữ liệu | PostgreSQL 16 | schema `raw`, `staging`, `intermediate`, `marts` |
| Biến đổi & kiểm thử | dbt 1.10 (dbt-postgres) | virtualenv riêng để không xung đột thư viện với Airflow |
| Phân tích / phục vụ | DuckDB 1.1 | bản sao tầng marts dạng một file |
| Dashboard | Streamlit 1.68 + ECharts | |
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

## 4. Nguồn dữ liệu

| Website | Loại | Danh mục | Sản phẩm/ngày | Cách lấy đủ dữ liệu | Độ phủ |
|---|---|---|---|---|---|
| **Co.op Online** | Siêu thị | 44 | ~11.700 | Bấm "Xem thêm sản phẩm" đến đủ số web công bố | 100% |
| **Lotte Mart** (kho `vi-nsg`) | Siêu thị | 17 | ~9.100 | Cuộn trang đến đủ số web công bố | 100% |
| **Kingfoodmart** | Siêu thị cao cấp | 13 | ~6.500 | Cuộn tải tiếp (infinite scroll) | ~71% |
| **Siêu thị GO!** (GO! An Lạc) | Đại siêu thị | 16 | ~3.800–5.000 | Xác nhận siêu thị, bấm "Xem thêm", không tải ảnh | web không ghi tổng |
| **Bách Hóa Xanh** | Siêu thị | 86 | ~2.200 | Bấm "Xem thêm" đến hết | web không ghi tổng |
| **The Coffee House** | Chuỗi cà phê | 1 menu | 74 món | Trang đặt hàng hiện sẵn menu | – |
| **Domino's Pizza** | Chuỗi pizza | 6 | 68 món | Dữ liệu có sẵn trong HTML | – |
| **Lotteria** | Gà rán / burger | 1 menu | 67 món | Mở trang menu, cuộn hết | – |

**Vì sao cần Selenium:** HTML ban đầu của phần lớn các web không chứa đủ giá – dữ liệu chỉ hiện sau khi trình duyệt
chạy JavaScript (gọi API nội bộ, bấm "Xem thêm", chọn siêu thị).

**Nguyên tắc thu thập có trách nhiệm:**
- Đọc robots.txt trước mỗi trang; **tự chặn cả các request ngầm** mà robots.txt cấm.
- Nghỉ 3 giây giữa các trang; mỗi website chỉ một trình duyệt, đi tuần tự; chạy lúc 5 giờ sáng.
- Không đăng nhập, không tạo tài khoản, không vượt CAPTCHA, không gọi API có chữ ký bảo mật – chỉ dữ liệu công khai.
- Web bắt buộc chọn cửa hàng mới hiện giá → chọn **một cửa hàng công khai cố định** và ghi rõ (GO! An Lạc, TP.HCM).

**Website đã khảo sát nhưng không dùng:** KFC (trang trắng khi chạy headless), WinMart và Phúc Long (robots.txt cấm
đường dẫn cần để hiển thị trang), AEON eShop và McDonald's (chặn truy cập tự động – 403), MM Mega Market (robots.txt chặt).

---

## 5. Luồng xử lý trên Airflow

### DAG `crawl_fnb` – chạy hằng ngày

```mermaid
flowchart LR
    A[ensure_raw_tables] --> B[list_targets] --> C["crawl_site [8]<br/>3 web song song"] --> D["parse_load_site [8]"] --> E[summarize]
    D --> F{has_new_data} --> G[dbt_seed] --> H[dbt_run] --> I[dbt_test] --> J[dbt_docs_generate]
    I --> K[load_duckdb]
```

| Task | Làm gì |
|---|---|
| `list_targets` | Đọc danh sách (web, danh mục), bỏ phần đã thu thập hôm nay |
| `crawl_site` | Mỗi website một task (dynamic mapping), tối đa 3 web cùng lúc; lưu HTML gốc nén theo ngày |
| `parse_load_site` | Tách sản phẩm → xóa snapshot cùng ngày rồi nạp lại (**idempotent**, chạy lại không trùng) → ghi nhật ký thu thập. Một web lỗi không chặn các web khác |
| `has_new_data` | Không có dữ liệu mới thì bỏ qua toàn bộ bước dbt |
| `dbt_seed` → `dbt_run` → `dbt_test` | Dựng 23 model, chạy 111 kiểm tra; lỗi → dừng, không nạp DuckDB |
| `dbt_docs_generate` | Sinh tài liệu và sơ đồ lineage |
| `load_duckdb` | Chép 9 bảng marts sang DuckDB, đối soát số dòng từng bảng, ghi file tạm rồi mới thay file chính |

- **Lịch** `5 5-23 * * *`: lượt chính lúc 05:05, các giờ sau chỉ thu thập những danh mục còn thiếu hoặc bị lỗi.
- **Chịu lỗi:** danh mục lỗi được ghi lý do và thử lại ở lượt sau; task chỉ báo lỗi khi toàn bộ danh mục của một web hỏng.
- **Thời gian** một lượt đầy đủ: ~1–1,5 giờ (phần lớn là website chậm nhất); dbt + DuckDB ~3 phút.
- **Tham số khi chạy tay:** chọn `sites` / `categories`, `force` để thu thập lại, `show_browser` để xem trình duyệt
  tự cào (dùng khi demo).

### DAG `transform_only` – chạy tay
Chỉ chạy dbt + nạp DuckDB từ dữ liệu raw đã có, không cào web. Tham số `full_refresh` (dựng lại model nạp tăng dần)
và `select` (chạy một phần, cú pháp dbt).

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
    end
    R1 --> S1 & S3
    R2 --> S4
    S1 --> I1
    I3 & I4 --> M2
    M2 --> M3 & M4
    S3 --> M5
    S4 --> M6
```

| Tầng | Vai trò | Lưu dạng |
|---|---|---|
| **raw** | Dữ liệu nguyên trạng do Airflow nạp: 1 dòng = 1 sản phẩm × 1 web × 1 ngày (23 cột, giữ cả JSON gốc) | bảng |
| **staging** | Làm sạch, đổi tên, ép kiểu; mỗi nguồn một model | view |
| **intermediate** | Gộp 5 siêu thị, loại trùng, **tách quy cách → đơn giá chuẩn**, so giá với lần thu thập trước | view; `int_product_pack_parsed` là bảng **nạp tăng dần** |
| **marts** | Mô hình hình sao + bảng tổng hợp cho dashboard | bảng |

**Tách quy cách → đơn giá chuẩn:** mỗi web ghi quy cách một kiểu, nên phải quy về cùng đơn vị mới so sánh được.

| Cách ghi trên web | Hiểu là | Kết quả |
|---|---|---|
| `Lốc 24 Lon … 320ml` | số bao bì × dung tích | 7.680ml |
| `Hộp 272g (16 gói)` | khối lượng đã là tổng | 272g |
| `Thùng 48x110ml`, `180ml x 4` | số lượng × dung tích | 5.280ml, 720ml |
| `3 thùng 24 chai 500ml` | hệ số thùng × số chai × dung tích | 36 lít |
| `Hộp 30 trứng` | tính theo quả | đ/quả |
| `Bia 1664 lon` | số trong tên thương hiệu → bỏ qua | 330ml |

Tỉ lệ tách được 95,8–98,8% tùy siêu thị; đối chiếu với đơn giá Bách Hóa Xanh ghi sẵn trên web: khớp 91,6% (sai số 5%).

**Bảng marts:**

| Bảng | Mỗi dòng là | Dùng để |
|---|---|---|
| `dim_site`, `dim_category`, `dim_date`, `dim_product` | web / nhóm / ngày / sản phẩm | Bảng mô tả |
| `fct_price_daily` | sản phẩm × ngày | Giá, giảm giá, đơn giá chuẩn, biến động so với lần trước |
| `mart_category_compare` | ngày × siêu thị × nhóm | Số sản phẩm, % giảm giá, đơn giá trung vị đ/kg, đ/lít |
| `mart_promotion` | ngày × sản phẩm đang giảm | Mức giảm, bậc giảm, ngày bắt đầu đợt giảm |
| `mart_fnb_menu` | ngày × món | Combo / món lẻ, khẩu phần, giá mỗi người |
| `mart_crawl_quality` | ngày × web | Tỉ lệ danh mục thành công, độ phủ, thời gian cào |

Danh mục của các web được gom về **17 nhóm chuẩn** (seed `seed_category_groups`) để so sánh chéo giữa các siêu thị.

---

## 7. Kiểm soát chất lượng dữ liệu

| Tầng | Kiểm soát | Khi vi phạm |
|---|---|---|
| Thu thập | robots.txt; **độ phủ** = số lấy được / số web công bố | Ghi vào nhật ký thu thập |
| Parse → raw | Số sản phẩm tách được = số dòng nạp; nạp trong 1 transaction | Danh mục bị bỏ qua có lý do, thử lại lượt sau |
| raw | `dbt source freshness`: cảnh báo sau 30 giờ, lỗi sau 72 giờ không có dữ liệu mới | Phát hiện pipeline ngừng nạp |
| staging | Khóa không trùng, giá > 0, giá gốc ≥ giá bán, giá trị hợp lệ | `dbt_test` lỗi → không nạp DuckDB |
| intermediate | 1 dòng / sản phẩm / ngày; đơn giá > 0; đối chiếu đơn giá với web | Lỗi → dừng (đối chiếu chỉ cảnh báo) |
| marts | Quan hệ fact → dim, ràng buộc logic giữa các cột | `dbt_test` lỗi → không nạp DuckDB |
| DuckDB | Đối soát số dòng PostgreSQL ↔ DuckDB | Lệch → giữ nguyên file cũ |

---

## 8. Dashboard

Streamlit + ECharts, theme nền kem (có chế độ tối), màu cố định cho từng website trên mọi trang (đã kiểm tra phân biệt
được với người mù màu).

| Trang | Nội dung |
|---|---|
| Tổng quan | Thẻ KPI có xu hướng theo ngày, thẻ từng website, bản đồ nhiệt % khuyến mãi theo nhóm × siêu thị |
| So sánh siêu thị | Siêu thị rẻ / đắt nhất theo nhóm, chỉ số giá (100 = mức giữa), tìm một sản phẩm ở mọi siêu thị |
| Khuyến mãi | Lọc theo siêu thị / nhóm, phân bố mức giảm, 50 sản phẩm giảm sâu nhất kèm link |
| Biến động giá | Tăng / giảm giá theo nhóm, phân bố mức thay đổi, lịch sử giá một sản phẩm |
| Menu F&B | So sánh 3 chuỗi, khoảng giá theo nhóm món, combo so với món lẻ, giá mỗi người |
| Chất lượng pipeline | Tỉ lệ thu thập thành công từng web, số dòng nạp và thời gian cào theo ngày |

Dashboard đọc file DuckDB ở chế độ chỉ đọc và tự nhận dữ liệu mới sau mỗi lượt DAG chạy – không cần khởi động lại.

---

## 9. Cài đặt và chạy

**Yêu cầu:** Docker Desktop.

```bash
cd elt-data-engineering-datn/docker
cp .env.example .env          # điền mật khẩu, khóa bí mật
docker compose up -d          # lần đầu build image vài phút
docker compose ps             # kiểm tra các container đang chạy
```

| Giao diện | Địa chỉ |
|---|---|
| Airflow | http://localhost:8080 (tài khoản admin khai báo trong `.env`) |
| Dashboard | http://localhost:8501 |
| Selenium Grid / xem trình duyệt | http://localhost:4444/ui · http://localhost:7900 |
| PostgreSQL | `localhost:5433`, database `warehouse` |

Trong Airflow: bật DAG `crawl_fnb` để tự chạy mỗi ngày, hoặc bấm ▶ để chạy ngay. Dùng DAG `transform_only` khi chỉ
muốn chạy lại dbt + DuckDB.

**Mở link công khai** (cho người ngoài xem, không cần mở cổng mạng):

```bash
docker compose --profile public up -d tunnel tunnel-airflow
docker logs elt-tunnel 2>&1 | grep trycloudflare          # link dashboard
docker logs elt-tunnel-airflow 2>&1 | grep trycloudflare  # link Airflow
```

> Dừng hệ thống bằng `docker compose stop`. **Không** dùng `docker compose down -v` – lệnh này xóa volume dữ liệu.

---

## 10. Cấu trúc thư mục

```
kltn/
├── elt-data-engineering-datn/         mã nguồn hệ thống
│   ├── docker/                        cấu hình Docker – chạy `docker compose` tại đây
│   │   ├── docker-compose.yml
│   │   ├── .env.example
│   │   ├── dockerfiles/               Dockerfile.airflow, Dockerfile.dashboard (+ .dockerignore)
│   │   └── postgres/init/             tạo database warehouse lần đầu
│   ├── requirements.txt, constraints.txt            thư viện Airflow (+ khóa phiên bản)
│   ├── requirements-dbt.txt, constraints-dbt.txt    thư viện dbt (+ khóa phiên bản)
│   ├── dags/                          crawl_fnb, transform_only, smoke_test
│   ├── plugins/fnb/                   crawler: 1 module / website, robots.txt, nạp dữ liệu, chép DuckDB
│   ├── dbt/                           models (staging, intermediate, marts), seeds, tests
│   ├── dashboard/                     ứng dụng Streamlit (6 trang)
│   ├── sql/                           truy vấn khám phá dữ liệu
│   └── crawl-airflow-selenium/        bản thử nghiệm Selenium + Airflow ban đầu
├── bao_cao_latex/                     báo cáo đồ án viết bằng LaTeX (XeLaTeX + Biber), theo mẫu Khoa
└── tai_lieu_DATN/                     tài liệu đồ án: đề cương, hình, biểu mẫu
```

---

## 11. Hạn chế và hướng phát triển

**Hạn chế:**
- Hệ thống chạy trên máy cá nhân: ngày máy tắt không có dữ liệu (website chỉ hiển thị giá hiện tại).
- Các website không công bố số lượng đã bán.
- Giá phụ thuộc khu vực: dùng một kho / cửa hàng cố định cho các web bắt buộc chọn.
- Một số web chậm hoặc không tải đủ (GO! ~60–90 phút/lượt; Kingfoodmart độ phủ ~71%).
- Chưa ghép được cùng một sản phẩm giữa các siêu thị (mỗi web một kiểu mã) – hiện so sánh theo nhóm hàng bằng đơn
  giá trung vị và tìm theo tên.

**Hướng phát triển:**
- Chạy trên máy chủ 24/7; triển khai bằng Kubernetes (vd. K3s) khi cần mở rộng.
- Dashboard theo hướng công cụ BI: đăng nhập, phân quyền, bộ lọc chung, người dùng tự tạo biểu đồ.
- Link cố định bằng tên miền riêng + Cloudflare Access.
- Ghép sản phẩm giữa các siêu thị theo mã vạch / tên để so sánh từng sản phẩm.

---

**Tác giả:** Ngô Anh Tuấn – Đồ án tốt nghiệp ngành Công nghệ dữ liệu.

# Hệ thống ELT thu thập giá thực phẩm & đồ uống

> Đồ án tốt nghiệp – Ngô Anh Tuấn (2174802010464) · Cập nhật: **06/12/2026**

Hệ thống **tự động** thu thập giá sản phẩm hằng ngày từ **8 website** (5 siêu thị + 3 chuỗi F&B) bằng **Selenium**,
điều phối bằng **Airflow**, lưu vào **PostgreSQL**, biến đổi theo **dbt 4 tầng**, chép sang **DuckDB** và hiển thị
trên dashboard **Streamlit**. Toàn bộ chạy bằng **Docker Compose** trên máy local.

| Thành phần | Hiện trạng |
|---|---|
| Thu thập (Extract + Load) | DAG `crawl_fnb` tự chạy 05:05 mỗi ngày · 8 website · 184 danh mục · 3 web song song · ~33.600 sản phẩm/ngày |
| Dữ liệu | 4 ngày (03–06/12), **91.134 dòng** ở tầng raw |
| Biến đổi (Transform) | dbt 4 tầng: **23 model** + 2 seed · **110 test đạt + 1 cảnh báo** · tự chạy sau mỗi lượt nạp dữ liệu mới |
| Phục vụ | Task `load_duckdb` chép 9 bảng marts sang DuckDB → dashboard Streamlit **6 trang** |
| Truy cập từ xa | Link công khai qua Cloudflare Quick Tunnel cho dashboard và Airflow (mục 8.6) |

---

## Mục lục
1. [Bài toán](#1-bài-toán)
2. [Kiến trúc](#2-kiến-trúc)
3. [Nguồn dữ liệu](#3-nguồn-dữ-liệu)
4. [Điều phối bằng Airflow](#4-điều-phối-bằng-airflow)
5. [Kho dữ liệu và dbt](#5-kho-dữ-liệu-và-dbt)
6. [Kiểm soát chất lượng dữ liệu](#6-kiểm-soát-chất-lượng-dữ-liệu)
7. [Dashboard](#7-dashboard)
8. [Hướng dẫn vận hành](#8-hướng-dẫn-vận-hành)
9. [Docker, phiên bản thư viện, bảo mật](#9-docker-phiên-bản-thư-viện-bảo-mật)
10. [Cấu trúc thư mục](#10-cấu-trúc-thư-mục)
11. [Quá trình thực hiện](#11-quá-trình-thực-hiện)
12. [Hạn chế và hướng phát triển](#12-hạn-chế-và-hướng-phát-triển)
13. [Thuật ngữ](#13-thuật-ngữ)

---

## 1. Bài toán

**Người dùng mục tiêu:** chủ một chuỗi bán lẻ / F&B quy mô nhỏ cần theo dõi giá thị trường để định giá và lên khuyến mãi.

**Câu hỏi hệ thống trả lời được:**
- Cùng một nhóm hàng (thịt, gia vị, đồ uống...), siêu thị nào rẻ hơn và chênh bao nhiêu (theo đơn giá đ/kg, đ/lít)?
- Mỗi ngày có bao nhiêu sản phẩm đang giảm giá, giảm sâu bao nhiêu?
- Giá thay đổi thế nào theo ngày (tăng, giảm, bắt đầu / kết thúc khuyến mãi)?
- Các chuỗi thức ăn nhanh định giá combo so với món lẻ thế nào?

**Trọng tâm kỹ thuật:** tự động hóa trọn luồng ELT – từ website đến dashboard, không cần thao tác tay.

---

## 2. Kiến trúc

```mermaid
flowchart LR
    subgraph WEB["Website nguồn (8)"]
        SM["5 siêu thị<br/>Bách Hóa Xanh · Lotte Mart<br/>Co.op Online · Kingfoodmart · GO!"]
        FB["3 chuỗi F&B<br/>Lotteria · Domino's<br/>The Coffee House"]
    end
    subgraph DOCKER["Docker Compose (máy local)"]
        SEL["Selenium<br/>(tối đa 3 Chrome)"]
        subgraph AF["Airflow – DAG crawl_fnb"]
            C["crawl_site<br/>mở trang, lưu HTML gốc"]
            P["parse_load_site<br/>tách sản phẩm, nạp raw"]
            T["dbt seed / run / test"]
            L["load_duckdb"]
        end
        HTML[("data/raw/fnb<br/>HTML gốc theo ngày")]
        subgraph PG["PostgreSQL – database warehouse"]
            RAW["raw"] --> STG["staging"] --> INT["intermediate"] --> MART["marts"]
        end
        DUCK[("DuckDB<br/>fnb_marts.duckdb")]
        DASH["Dashboard<br/>Streamlit"]
    end
    WEB -- "HTTP qua Chrome" --> SEL
    C -- "điều khiển" --> SEL
    C --> HTML --> P --> RAW
    T -. "chạy" .-> STG
    MART --> L --> DUCK --> DASH
```

**Luồng 5 bước** (theo định hướng của người hướng dẫn):

| # | Bước | Công cụ |
|---|---|---|
| 1 | **Crawl** lúc 05:05, lưu HTML gốc | Airflow + Selenium |
| 2 | **Parse + load** vào tầng raw | Airflow + Python + PostgreSQL |
| 3 | **dbt run**: staging → intermediate → marts | dbt (task trong DAG) |
| 4 | **dbt test**: kiểm tra chất lượng dữ liệu | dbt (task trong DAG) |
| 5 | **Load DuckDB** → dashboard | Airflow + DuckDB → Streamlit |

**Các container:**

| Container | Vai trò | Cổng trên máy |
|---|---|---|
| `elt-postgres` | PostgreSQL 16: database `airflow` (lịch sử chạy) + `warehouse` (dữ liệu) | 5433 |
| `elt-airflow-webserver` | Giao diện Airflow 2.10.5 | 8080 |
| `elt-airflow-scheduler` | Lập lịch, chạy task (LocalExecutor), chứa cả dbt 1.10 | – |
| `elt-selenium` | Chrome điều khiển từ xa (Selenium Grid 4.54), tối đa 3 phiên cùng lúc | 4444; xem trình duyệt: 7900 |
| `elt-dashboard` | Dashboard Streamlit, chỉ **đọc** file DuckDB | 8501 |
| `elt-tunnel`, `elt-tunnel-airflow` | (bật khi cần) link công khai cho dashboard / Airflow | – |

Các cổng chỉ mở trên máy này (`127.0.0.1`); người ngoài truy cập qua link Cloudflare (mục 8.6).

---

## 3. Nguồn dữ liệu

Số liệu lượt chạy ngày 06/12/2026:

| Website | Loại | Danh mục | Sản phẩm | Cách lấy đủ dữ liệu | Độ phủ |
|---|---|---|---|---|---|
| **Co.op Online** | Siêu thị | 44 | 11.711 | Bấm "Xem thêm sản phẩm" đến đủ "(N sản phẩm)" | 100% |
| **Lotte Mart** (kho `vi-nsg`) | Siêu thị | 17 nhóm cha | 9.120 | Cuộn trang đến đủ "N sản phẩm" | 100% |
| **Kingfoodmart** | Siêu thị cao cấp | 13 | 6.574 | Cuộn tải tiếp (infinite scroll) | ~71% |
| **Siêu thị GO!** (GO! An Lạc) | Đại siêu thị | 16 | 3.820 | Xác nhận siêu thị, bấm "Xem thêm sản phẩm", không tải ảnh | web không ghi tổng |
| **Bách Hóa Xanh** | Siêu thị | 86 | 2.179 | Bấm "Xem thêm" đến hết nút | web không ghi tổng |
| **The Coffee House** | Chuỗi cà phê | 1 menu | 74 món | Trang `/order` hiện sẵn menu | – |
| **Domino's Pizza** | Chuỗi pizza | 6 nhóm món | 68 món | Danh sách món có sẵn trong HTML | – |
| **Lotteria** | Gà rán / burger | 1 menu | 67 món | Mở trang menu, cuộn hết | – |

**Vì sao cần Selenium:** HTML ban đầu của phần lớn các web không chứa đủ giá – dữ liệu chỉ hiện sau khi trình duyệt
chạy JavaScript (tải qua API nội bộ, bấm "Xem thêm", chọn siêu thị).

**Nguyên tắc thu thập:**
- Đọc robots.txt trước mỗi trang và **tự chặn các request ngầm bị robots.txt cấm** (qua Chrome DevTools).
- Nghỉ 3 giây giữa các trang; mỗi web chỉ 1 trình duyệt, đi tuần tự từng trang.
- Không đăng nhập, không tạo tài khoản, không vượt CAPTCHA, không gọi API có chữ ký bảo mật; chỉ dữ liệu công khai.
- Web bắt buộc chọn cửa hàng mới hiện giá → chọn **1 cửa hàng cố định, công khai** và ghi rõ: GO! → GO! An Lạc
  (TP.HCM); Lotte áp giá kho `vi-nsg`.

**Website đã thử nhưng không dùng:** KFC (trang trắng trong Chrome headless), WinMart và Phúc Long (robots.txt cấm
`/_next/` – đường dẫn trang cần để hiển thị), AEON eShop và McDonald's (trả 403 – chặn truy cập tự động),
MM Mega Market (robots.txt chặt).

---

## 4. Điều phối bằng Airflow

### 4.1. DAG `crawl_fnb` (chính)

```mermaid
flowchart LR
    A[ensure_raw_tables] --> B[list_targets] --> C["crawl_site [8]<br/>3 web song song"] --> D["parse_load_site [8]"] --> E[summarize]
    D --> F{has_new_data} --> G[dbt_seed] --> H[dbt_run] --> I[dbt_test] --> J[dbt_docs_generate]
    I --> K[load_duckdb]
```

| Task | Làm gì |
|---|---|
| `ensure_raw_tables` | Tạo 2 bảng raw nếu chưa có |
| `list_targets` | Đọc `plugins/fnb/categories.yaml`, bỏ các (web, danh mục) đã thu thập hôm nay → mỗi web một nhóm việc |
| `crawl_site` | Selenium mở từng danh mục, tải đủ sản phẩm, **lưu HTML gốc** ra đĩa. Tối đa 3 web cùng lúc, mỗi task tối đa 150 phút |
| `parse_load_site` | Đọc HTML đã lưu → tách sản phẩm → xóa snapshot cùng ngày rồi nạp lại (chạy lại không trùng) → ghi nhật ký. Vẫn chạy khi có web cào lỗi: một web hỏng không chặn các web khác |
| `summarize` | In bảng tổng kết và danh sách danh mục bị bỏ qua |
| `has_new_data` | Cổng vào bước Transform: lượt này có nạp được ít nhất 1 danh mục không? Không → bỏ qua dbt |
| `dbt_seed` → `dbt_run` → `dbt_test` | Nạp bảng tra cứu, dựng 23 model, chạy 111 kiểm tra; test lỗi → dừng, **không** nạp dữ liệu lỗi sang DuckDB |
| `dbt_docs_generate` | Sinh tài liệu và sơ đồ **lineage** (`dbt/target/static_index.html`) |
| `load_duckdb` | Chép 9 bảng `marts.*` sang `datawarehouse/duckdb/fnb_marts.duckdb`: đối soát số dòng từng bảng, ghi file tạm rồi mới thay file chính |

**Lịch và hành vi:**
- Lịch `5 5-23 * * *`: chạy 05:05; các giờ sau chỉ kiểm tra – mỗi (web, danh mục) thu thập **1 lần/ngày**. Máy không
  bật 24/7 nên ngày nào bật máy là ngày đó có dữ liệu.
- Danh mục lỗi (trang trống, quá giờ chờ, không tách được sản phẩm) → ghi `skipped` kèm lý do, chạy tiếp và thử lại
  ở lượt sau. Task chỉ đỏ khi **toàn bộ** danh mục của một web hỏng.
- Các lượt không có dữ liệu mới → task dbt hiện màu hồng (skipped), không chạy lại dbt.

**Một lượt đầy đủ** (05:05, chưa có dữ liệu hôm nay):

| # | Task | Thời gian đo thực tế |
|---|---|---|
| 1 | `ensure_raw_tables`, `list_targets` | vài giây |
| 2 | `crawl_site` × 8 (3 web song song) | ~1–1,5 giờ – GO! lâu nhất (~60–90 phút), 7 web còn lại ~50 phút |
| 3 | `parse_load_site` × 8 | vài giây / web |
| 4 | `dbt_seed` → `dbt_run` | ~1–2 phút |
| 5 | `dbt_test` | ~30 giây |
| 6 | `dbt_docs_generate` ‖ `load_duckdb` | ~20 giây / ~10 giây |

### 4.2. DAG `transform_only` (chạy tay)
`dbt_seed → dbt_run → dbt_test → dbt_docs_generate ‖ load_duckdb` – **không cào website**. Dùng khi sửa model dbt
hoặc muốn dựng lại marts và dashboard từ dữ liệu raw đã có. Tham số:
- `full_refresh = true`: dựng lại toàn bộ model nạp tăng dần (sau khi sửa quy tắc tách quy cách);
- `select`: chỉ chạy một phần, cú pháp dbt (vd. `marts`, `int_product_pack_parsed+`).

### 4.3. DAG `smoke_test_local_env`
Kiểm tra môi trường: kết nối PostgreSQL, DuckDB và dbt (`dbt debug`, chạy thử model kiểm tra) – chạy tay khi mới dựng máy.

---

## 5. Kho dữ liệu và dbt

### 5.1. Tầng raw (PostgreSQL, schema `raw`)

| Bảng | Mỗi dòng là | Cột chính |
|---|---|---|
| `fnb_product_snapshot` (23 cột) | 1 sản phẩm × 1 web × 1 ngày | giá bán, giá gốc, % giảm, quy cách, đơn giá web ghi, khuyến mãi, đánh giá, lượt xem, nhóm món, `category_group`, `payload` (JSON gốc) |
| `_ingestion_log` | 1 lần thu thập 1 (web, danh mục) | thời gian cào, số thẻ thấy, tổng web công bố, số dòng nạp, **độ phủ**, trạng thái, lý do lỗi |

| Ngày | Số website | Số dòng | Sản phẩm khác nhau |
|---|---|---|---|
| 03/12 | 3 | 11.410 | 10.712 |
| 04/12 | 3 | 11.412 | 10.714 |
| 05/12 | 8 | 34.699 | 33.864 |
| 06/12 | 8 | 33.613 | 32.643 |

`category_group` gom danh mục của các web về **17 nhóm chuẩn** (thịt, thủy sản, rau củ, gia vị, sữa, đồ uống...) để
so sánh được giữa các siêu thị. Kingfoodmart chỉ có 13 danh mục lớn nên dbt xếp lại nhóm theo danh mục con trong URL
sản phẩm (vd. `tom-muc-cua` → thủy sản).

### 5.2. Bốn tầng dbt

```mermaid
flowchart LR
    subgraph RAW[raw]
        R1[(fnb_product_snapshot)]
        R2[(_ingestion_log)]
    end
    subgraph STG[staging]
        S1["stg_bhx / lotte / coop /<br/>kfm / go __products"]
        S3["stg_lotteria / dominos /<br/>tch __menu"]
        S4[stg_ingestion_log]
    end
    subgraph SEED[seeds]
        D1[seed_category_groups]
        D2[seed_sites]
    end
    subgraph INT[intermediate]
        I1[int_products_unioned] --> I2[int_products_deduped] --> I3[int_product_pack_parsed] --> I4[int_price_changes]
    end
    subgraph MART[marts]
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
    S1 --> I1
    I3 --> M0 & M2
    I4 --> M2
    M2 --> M3 & M4
    S3 --> M5
    S4 --> M6
    D1 & D2 --> M1
```

| Tầng | Vai trò | Lưu dạng | Số model |
|---|---|---|---|
| **staging** | Làm sạch, đổi tên, ép kiểu; mỗi nguồn 1 model, không join | view | 10 (8 nguồn + nhật ký + kiểm tra kết nối) |
| **intermediate** | Gộp 5 siêu thị, loại trùng, **tách quy cách → đơn giá chuẩn**, so giá với lần trước | view; riêng `int_product_pack_parsed` là bảng nạp tăng dần | 4 |
| **marts** | Bảng cuối cho phân tích / dashboard: mô hình hình sao + bảng tổng hợp | bảng | 9 |

**Staging** – mỗi nguồn một model: `stg_bhx__products`, `stg_lotte__products`, `stg_coop__products`,
`stg_kfm__products`, `stg_go__products` (siêu thị); `stg_lotteria__menu`, `stg_dominos__menu`, `stg_tch__menu`
(chuỗi F&B, cùng cấu trúc cột); `stg_ingestion_log` (chất lượng nguồn). Quy ước: `product_key = <site>:<product_id>`,
cột giá có hậu tố `_vnd`, không giảm giá thì `discount_pct = 0`.

**Intermediate:**

| Model | Điểm chính |
|---|---|
| `int_products_unioned` | Gộp 5 siêu thị về cùng cấu trúc cột (3 chuỗi F&B đi nhánh riêng) |
| `int_products_deduped` | Mỗi sản phẩm 1 dòng/ngày (sản phẩm nằm ở nhiều danh mục được giữ danh sách nhóm) |
| `int_product_pack_parsed` | Tách quy cách từ tên → **đơn giá chuẩn** đ/kg, đ/lít, đ/đơn vị. Nạp tăng dần: mỗi lượt chỉ tính lại ngày mới nhất |
| `int_price_changes` | So với lần thu thập trước của chính sản phẩm: tăng / giảm giá, bắt đầu / hết khuyến mãi |

Quy tắc tách quy cách (rút ra từ dữ liệu thực tế):

| Cách ghi | Hiểu là | Kết quả |
|---|---|---|
| `Lốc 24 Lon … 320ml`, `4 hộp 180ml` | Số bao bì đứng **trước** khối lượng → nhân | 7.680ml |
| `Hộp 272g (16 gói)` | Số bao bì đứng **sau** → khối lượng đã là tổng | 272g |
| `18G x 12 Gói`, `12 Gói x 5G` | Ghi rõ khối lượng × số lượng | 216g, 60g |
| `Thùng 48x110ml`, `180ml x 4` | Số lượng × dung tích, không có chữ bao bì | 5.280ml, 720ml |
| `3 thùng 24 chai 500ml` | Thêm hệ số thùng / lốc | 36 lít |
| `Hộp 30 trứng` | Tính theo quả | đ/quả |
| `Bia 1664 lon`, `Nui Số 73` | Số trong tên thương hiệu → bỏ | 330ml, 500g |

Tỉ lệ tách được: Lotte 98,8% · Bách Hóa Xanh 98,7% · GO! 96,8% · Kingfoodmart 96,3% · Co.op 95,8%. Kiểm tra chéo với
đơn giá đ/kg Bách Hóa Xanh ghi sẵn trên web: khớp 91,6% trong sai số 5%.

**Marts:**

| Bảng | Mỗi dòng là | Dùng để |
|---|---|---|
| `dim_site`, `dim_category`, `dim_date` | web / nhóm / ngày | Bảng mô tả; `dim_date.has_data` cho biết ngày đó có thu thập |
| `dim_product` | 1 sản phẩm siêu thị | Thuộc tính mới nhất, quy cách, ngày xuất hiện đầu / cuối |
| `fct_price_daily` | sản phẩm × ngày | Giá, giảm giá, đơn giá chuẩn, biến động so với lần trước |
| `mart_category_compare` | ngày × siêu thị × nhóm | Số sản phẩm, % đang giảm giá, đơn giá **trung vị** đ/kg, đ/lít |
| `mart_promotion` | ngày × sản phẩm đang giảm | Mức giảm, bậc giảm, ngày bắt đầu đợt giảm |
| `mart_fnb_menu` | ngày × món (3 chuỗi F&B) | Combo / món lẻ, khẩu phần, giá mỗi người, biến động giá |
| `mart_crawl_quality` | ngày × web | Danh mục thành công / bỏ qua / lỗi, số dòng nạp, độ phủ, thời gian cào |

---

## 6. Kiểm soát chất lượng dữ liệu

| Tầng | Kiểm soát | Khi vi phạm |
|---|---|---|
| Thu thập | robots.txt (cả request ngầm); **độ phủ** = lấy được / web công bố | Trang bị cấm → không mở; độ phủ ghi vào nhật ký |
| Parse → raw | Số sản phẩm tách được = số dòng nạp; nạp trong 1 transaction | Danh mục `skipped` (có lý do), thử lại lượt sau |
| raw (dbt source) | `dbt source freshness`: không quá 30 giờ (cảnh báo) / 72 giờ (lỗi) chưa cập nhật | Báo khi pipeline ngừng nạp |
| staging | Khóa không trùng, giá > 0, giá gốc ≥ giá bán, `site` hợp lệ, `category_group` có trong seed | `dbt_test` đỏ → không nạp DuckDB |
| intermediate | 1 dòng / sản phẩm / ngày; đơn giá chuẩn > 0; kiểm tra chéo đơn giá tự tính với đơn giá web ghi | Lỗi → dừng; kiểm tra chéo chỉ cảnh báo |
| marts | Khóa fact / dim, quan hệ fact → dim, ràng buộc logic (số giảm giá ≤ tổng...) | `dbt_test` đỏ → không nạp DuckDB |
| DuckDB | Đối soát số dòng PostgreSQL ↔ DuckDB; ghi file tạm rồi mới thay | Lệch → task đỏ, file cũ giữ nguyên |

Tổng cộng **111 kiểm tra**: 110 test bắt buộc đạt + 1 kiểm tra chéo ở mức cảnh báo.

---

## 7. Dashboard

Streamlit 1.68, biểu đồ ECharts, theme nền kem (có chế độ tối). Mở <http://localhost:8501> hoặc link công khai (mục 8.6).

| Trang | Bảng marts | Nội dung |
|---|---|---|
| Tổng quan | `fct_price_daily`, `mart_category_compare`, `mart_promotion` | Thẻ KPI có xu hướng theo ngày, thẻ từng website, số sản phẩm theo nhóm, bản đồ nhiệt % khuyến mãi nhóm × siêu thị |
| So sánh siêu thị | `mart_category_compare`, `fct_price_daily` | Siêu thị rẻ / đắt nhất theo nhóm; **chỉ số giá** (100 = mức giữa); **tìm một sản phẩm ở mọi siêu thị** |
| Khuyến mãi | `mart_promotion` | Lọc siêu thị / nhóm; bậc giảm giá; 50 sản phẩm giảm sâu nhất kèm link |
| Biến động giá | `fct_price_daily` | Tăng / giảm theo nhóm, phân bố mức thay đổi, lịch sử giá một sản phẩm |
| Menu F&B | `mart_fnb_menu` | So sánh 3 chuỗi; theo từng chuỗi: khoảng giá theo nhóm món, combo / món lẻ, giá mỗi người |
| Chất lượng pipeline | `mart_crawl_quality` | Tỉ lệ danh mục thành công mỗi web, số dòng nạp và thời gian cào theo ngày |

- **Tự cập nhật:** đọc DuckDB ở chế độ chỉ đọc, mở rồi đóng ngay; cache theo thời điểm sửa file → sau khi DAG chạy
  `load_duckdb`, tải lại trang là thấy số liệu mới.
- **So sánh đủ các website:** mặc định **"Mới nhất của mỗi siêu thị"** – mỗi web lấy lần thu thập mới nhất của chính
  nó; vẫn chọn được một ngày cụ thể.
- **Màu cố định theo website** trên mọi trang (đã kiểm tra phân biệt được với người mù màu); tăng giá đỏ / giảm giá
  xanh lá, luôn kèm nhãn.
- **Sửa giao diện:** thư mục `dashboard/` được mount vào container, lưu file trang là tự tải lại; sửa `ui.py`,
  `data.py` hoặc theme thì `docker restart elt-dashboard`.

---

## 8. Hướng dẫn vận hành

### 8.1. Khởi động / tắt
Mọi lệnh `docker compose ...` chạy trong thư mục **`docker/`** (file `.env` nằm cạnh `docker-compose.yml`).

```powershell
cd D:\kltn\elt-data-engineering-datn\docker
copy .env.example .env    # chỉ lần đầu, rồi điền mật khẩu trong .env
docker compose up -d      # lần đầu build image vài phút
docker compose ps         # 5 container chạy: postgres, airflow-scheduler, airflow-webserver, selenium, dashboard
docker compose stop       # tắt – KHÔNG dùng "docker compose down -v" (xóa sạch dữ liệu)
```

| Giao diện | Địa chỉ | Đăng nhập |
|---|---|---|
| Airflow | <http://localhost:8080> | `AIRFLOW_ADMIN_USER` / `AIRFLOW_ADMIN_PASSWORD` trong `docker/.env` |
| Dashboard | <http://localhost:8501> | không |
| Selenium Grid / xem trình duyệt | <http://localhost:4444/ui> · <http://localhost:7900> | VNC: mật khẩu mặc định `secret` |
| PostgreSQL (DBeaver) | `localhost:5433`, database `warehouse` | `WAREHOUSE_USER` / `WAREHOUSE_PASSWORD` trong `docker/.env` |

> **Sửa code trong `plugins/`** phải `docker compose restart airflow-scheduler` trước lượt chạy kế tiếp. Scheduler giữ
> bản module đã nạp; nếu không restart, DAG (đọc lại ngay) và code crawler (bản cũ) lệch nhau và task cào lỗi.

### 8.2. Đọc giao diện Airflow

| Màu ô | Nghĩa |
|---|---|
| Xanh lá | Thành công |
| Hồng (skipped) | Bỏ qua vì hôm nay đã đủ dữ liệu / không có dữ liệu mới – **bình thường** |
| Nâu nhạt (scheduled) | Đang chờ (đã có 3 web đang cào) |
| Vàng (up_for_retry) | Lỗi, chờ thử lại sau 5 phút |
| Đỏ / cam | Lỗi / task phía trước lỗi |

- Theo dõi tiến độ: bấm ô `crawl_site` → **Mapped Tasks** → chọn web → **Logs** (mỗi danh mục xong có 1 dòng `[OK]`).
- Chạy tay: nút ▶ → *Trigger DAG w/ config*: để trống = tất cả; `sites` / `categories` mỗi dòng một giá trị; bật
  `force` để thu thập lại dù hôm nay đã có.
- **Quay demo:** bật thêm `show_browser` (nên chọn 1 web ở `sites`, kèm `force`) → mở <http://localhost:7900> để xem
  Chrome tự mở trang, cuộn, bấm "Xem thêm".
- DAG đang **tắt** thì các task còn lại của lượt đang chạy dở cũng dừng – bật lại để chạy tiếp.

### 8.3. Chạy lại mà không cào lại

| Muốn | Cách |
|---|---|
| Chỉ cào phần còn thiếu hôm nay | Trigger bình thường – (web, danh mục) đã có trong ngày tự bỏ qua |
| Chỉ cào 1 web / vài danh mục | Trigger w/ config: điền `sites` / `categories` |
| Parse lại từ HTML đã lưu (sau khi sửa parser) | Bấm ô `parse_load_site` → **Clear** kèm *Downstream* |
| Chỉ chạy lại dbt + DuckDB | DAG **`transform_only`** → ▶ |

### 8.4. Chạy dbt bằng lệnh
```powershell
docker exec elt-airflow-scheduler bash -c "cd /opt/airflow/dbt && dbt deps && dbt seed && dbt run && dbt test"
docker exec elt-airflow-scheduler bash -c "cd /opt/airflow/dbt && dbt source freshness"
```
Bình thường không cần chạy tay vì DAG tự chạy dbt. Chạy một phần: `dbt run -s marts`, `dbt run -s int_product_pack_parsed+`,
`dbt test -s mart_promotion`. Sửa quy tắc tách quy cách thì dựng lại: `dbt run -s int_product_pack_parsed+ --full-refresh`.

**Sơ đồ lineage:** mở `dbt/target/static_index.html` bằng trình duyệt → nút **View Lineage Graph** (góc dưới phải).

### 8.5. Xem dữ liệu bằng DBeaver
- **PostgreSQL:** bộ 36 query soạn sẵn trong [`sql/kham_pha_du_lieu.sql`](sql/kham_pha_du_lieu.sql), chia theo tầng
  (raw, nhật ký thu thập, staging, intermediate, marts, kiểm tra chất lượng); chỉ có SELECT.
- **DuckDB** (`datawarehouse/duckdb/fnb_marts.duckdb`): New Connection → DuckDB → chọn file, bật **Read-only**. Ngắt
  kết nối sau khi xem – file đang mở thì `load_duckdb` không thay được (task tự thử lại 3 lần).

### 8.6. Link công khai (Cloudflare Quick Tunnel)
Cho người ngoài (giảng viên, hội đồng) xem dashboard và Airflow qua internet **mà không mở cổng mạng**: container
`cloudflared` nối ra Cloudflare và nhận link `https://<ngẫu-nhiên>.trycloudflare.com`. Không cần tài khoản Cloudflare.

```powershell
docker compose --profile public up -d tunnel tunnel-airflow        # bật 2 link
docker logs elt-tunnel 2>&1 | findstr trycloudflare                # link dashboard
docker logs elt-tunnel-airflow 2>&1 | findstr trycloudflare        # link Airflow
docker compose stop tunnel tunnel-airflow                          # tắt link
```

**Link đang dùng** (tạo ngày 06/12/2026):

| | Link | Đăng nhập | Quyền |
|---|---|---|---|
| Dashboard | https://remark-collaborative-roger-map.trycloudflare.com | không | chỉ xem |
| Airflow | https://remaining-vote-watch-blonde.trycloudflare.com | tài khoản riêng cho người xem (gửi riêng), vai trò **User** | xem DAG, lịch sử, log; chạy DAG, Clear task. **Không** vào Admin |

- Link chỉ mở được khi máy đang bật, và **đổi mỗi lần bật lại tunnel** – khi đó lấy link mới bằng 2 lệnh
  `docker logs` ở trên rồi cập nhật bảng này. Gặp lỗi 429 (xin link quá nhiều lần) thì đợi vài phút rồi bật lại.
- Không đưa tài khoản admin ra ngoài. Tạo tài khoản cho người xem:
  `docker exec elt-airflow-scheduler airflow users create --username <tên> --password <mật khẩu> --role User --firstname Khach --lastname Ngoai --email <email>`

### 8.7. Thêm danh mục / website
- **Danh mục:** thêm một dòng `{code, slug, group}` vào `plugins/fnb/categories.yaml`.
- **Website:** thêm module trong `plugins/fnb/` (có `SITE`, `ORIGIN`, `page_url`, `crawl`, `parse`) và đăng ký trong `registry.py`.
- **dbt:** thêm `stg_<web>__products.sql` (hoặc `__menu`), nối vào `int_products_unioned` (hoặc `mart_fnb_menu`), thêm
  web vào `seed_sites.csv` và danh sách hợp lệ trong `_sources.yml`; thêm màu trong `dashboard/ui.py`.
- Restart scheduler sau khi sửa `plugins/` (mục 8.1).

---

## 9. Docker, phiên bản thư viện, bảo mật

**Docker:** mọi file cấu hình Docker nằm trong `docker/` (xem mục 10). Hai image tự build:

| Image | File build | Build context |
|---|---|---|
| `elt-datn-airflow` | `docker/dockerfiles/Dockerfile.airflow` – Airflow 2.10.5 / Python 3.12, dbt trong virtualenv riêng `/opt/dbt_venv` | thư mục gốc project |
| `elt-datn-dashboard` | `docker/dockerfiles/Dockerfile.dashboard` – Python 3.12-slim + Streamlit | thư mục gốc project (file `.dockerignore` đi kèm chỉ cho vào `dashboard/`) |

`docker-compose.yml` khai báo `name: elt-data-engineering-datn` để giữ đúng tên project (và volume dữ liệu PostgreSQL)
dù file nằm trong thư mục `docker/`.

**Khóa phiên bản thư viện:** mỗi môi trường có một cặp `requirements` (cần gói gì) + `constraints` (gói đó và mọi gói
phụ thuộc đúng bản nào), chốt từ môi trường đang chạy ổn ngày 06/12/2026 – build lại luôn ra đúng các bản này.

| Môi trường | Cần gói gì | Khóa phiên bản | Số gói |
|---|---|---|---|
| Airflow | `requirements.txt` | `constraints.txt` (dựa trên constraints chính thức Airflow 2.10.5 / Python 3.12) | 384 |
| dbt | `requirements-dbt.txt` | `constraints-dbt.txt` | 56 |
| Dashboard | `dashboard/requirements.txt` | `dashboard/constraints.txt` | 36 |

Nâng cấp một thư viện: sửa bản trong file `constraints` tương ứng → `docker compose build` → chạy thử → commit.
Các image dùng sẵn (Selenium, cloudflared) được ghim theo digest.

**Lỗ hổng của image dashboard** (phần được mở ra ngoài qua Cloudflare) – quét bằng Trivy:
```bash
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy image --severity HIGH,CRITICAL elt-datn-dashboard:latest
```
- `Dockerfile.dashboard` chạy `apt-get upgrade` để cài các bản vá Debian đã phát hành. Nhận bản vá mới:
  `docker compose build --pull dashboard`.
- Gói Python: không có lỗ hổng HIGH/CRITICAL.
- Còn lại là lỗ hổng trong gói nền Debian (util-linux, ncurses, systemd-libs, sqlite, perl-base) mà Debian chưa có bản
  vá. Rủi ro thấp: container chỉ chạy Streamlit và đọc file DuckDB ở chế độ chỉ đọc.

---

## 10. Cấu trúc thư mục

```
elt-data-engineering-datn/
├── README.md
├── docker/                        mọi file cấu hình Docker – lệnh `docker compose ...` chạy ở đây
│   ├── docker-compose.yml         các service: postgres, airflow, selenium, dashboard, tunnel, dbt
│   ├── .env.example               mẫu biến môi trường → copy thành .env (không commit, chứa mật khẩu)
│   ├── dockerfiles/
│   │   ├── Dockerfile.airflow                 image Airflow + dbt
│   │   ├── Dockerfile.airflow.dockerignore    file loại khỏi build context của image Airflow
│   │   ├── Dockerfile.dashboard               image Streamlit
│   │   └── Dockerfile.dashboard.dockerignore  chỉ đưa thư mục dashboard/ vào build context
│   └── postgres/init/             script tạo database `warehouse` lần đầu khởi động PostgreSQL
│
├── requirements.txt, constraints.txt            thư viện Airflow (+ khóa phiên bản)
├── requirements-dbt.txt, constraints-dbt.txt    thư viện dbt (+ khóa phiên bản)
│
├── dags/
│   ├── dag_crawl_fnb.py           DAG chính: crawl → parse/load → dbt → DuckDB
│   ├── dag_transform_only.py      chỉ dbt + DuckDB (không cào) – chạy tay
│   └── dag_smoke_test.py          kiểm tra môi trường – chạy tay
├── plugins/fnb/                   crawler Selenium (Airflow tự nạp code trong plugins/)
│   ├── base.py                    khuôn dữ liệu, robots.txt, điều khiển Selenium
│   ├── bachhoaxanh.py, lottemart.py, cooponline.py, kingfoodmart.py, sieuthigo.py
│   ├── lotteria.py, dominos.py, thecoffeehouse.py      mỗi web: crawl() + parse()
│   ├── categories.yaml            web nào – danh mục nào – nhóm chuẩn nào
│   ├── storage.py                 lưu / đọc HTML gốc
│   ├── warehouse.py               tạo bảng raw, nạp dữ liệu, ghi nhật ký
│   ├── replica.py                 chép tầng marts sang DuckDB
│   └── registry.py                tên web → module
├── dbt/
│   ├── models/staging/            10 model + _sources.yml, _staging.yml
│   ├── models/intermediate/       4 model + _intermediate.yml
│   ├── models/marts/              9 bảng + _marts.yml
│   ├── tests/                     kiểm tra chéo đơn giá với web
│   ├── seeds/                     seed_category_groups.csv, seed_sites.csv
│   └── dbt_project.yml, profiles.yml
├── dashboard/                     Streamlit: streamlit_app.py, app_pages/ (6 trang), ui.py, data.py, .streamlit/
│                                  + requirements.txt, constraints.txt
├── sql/kham_pha_du_lieu.sql       36 query khám phá dữ liệu (DBeaver)
├── crawl-airflow-selenium/        bản thử nghiệm Selenium + Airflow ban đầu (02/12), trước khi gộp vào hệ thống chính
│
├── data/                          (không commit) raw/fnb/ – HTML gốc theo ngày
├── datawarehouse/duckdb/          (không commit) fnb_marts.duckdb – bản sao tầng marts cho dashboard
├── logs/                          (không commit) log Airflow
└── keys/                          (không commit) khóa dịch vụ (nếu dùng)
```

---

## 11. Quá trình thực hiện

| Thời gian | Giai đoạn | Kết quả |
|---|---|---|
| 04/10 | Dựng hạ tầng | Docker Compose: Airflow + PostgreSQL + dbt + DuckDB; DAG kiểm tra kết nối |
| 10/10 | Đề cương | Đề cương theo mẫu Khoa |
| 18/11 | Báo cáo giữa kỳ | Hội đồng góp ý: lấy **dữ liệu web** làm trọng tâm, trình bày cấu trúc từng web và cách xử lý khi bị chặn, tập trung một mảng |
| 19–26/11 | Khảo sát nguồn | 21 website: cấu trúc trang, robots.txt, rào cản |
| 27–29/11 | Thử nghiệm mảng điện máy | Crawler cho 6 web điện máy; hình thành các cơ chế dùng lại: robots.txt, nạp idempotent, nhật ký độ phủ |
| 02/12 | Định hướng của người hướng dẫn | Selenium là service riêng; luồng 5 task; dbt có lineage; mảng thực phẩm & F&B |
| 03/12 | Chuyển sang thực phẩm & đồ uống | Bỏ mảng điện máy; gộp Selenium vào hệ thống chính; DAG `crawl_fnb` tách bước crawl / parse |
| 04/12 | dbt 4 tầng | staging, intermediate (tách quy cách → đơn giá chuẩn), marts (mô hình hình sao); nối dbt và DuckDB vào DAG → tự động trọn luồng |
| 05/12 | Mở rộng nguồn + dashboard | Thêm Co.op Online, Kingfoodmart, GO!, Domino's, The Coffee House → 8 website; cào 3 web song song; dashboard Streamlit 6 trang; DAG `transform_only`; dbt nạp tăng dần |
| 06/12 | Ổn định + triển khai | Tăng tốc GO!; chế độ hiện trình duyệt để demo; khóa phiên bản thư viện; vá lỗ hổng image dashboard; link công khai qua Cloudflare; sắp xếp file Docker vào `docker/` |

**Đối chiếu yêu cầu của người hướng dẫn (02/12):**

| Yêu cầu | Trạng thái |
|---|---|
| Tự động hóa ELT trên Docker, điều phối bằng Airflow | ✅ |
| Selenium là service riêng | ✅ container `elt-selenium` |
| Mảng F&B / bán lẻ, người dùng là chuỗi nhỏ | ✅ siêu thị thực phẩm + chuỗi F&B |
| Task 1: crawl lúc 5–6h sáng | ✅ 05:05 |
| Task 2: parse dữ liệu thô → load database | ✅ HTML gốc → `raw.fnb_product_snapshot` |
| Dữ liệu nhiều, đều đặn | ✅ 8 website, ~33.600 sản phẩm/ngày |
| Nhiều trường để dựng nhiều bảng, nhiều chỉ số | 🟡 23 cột; các web không công bố số lượng đã bán |
| Task 3: `dbt run`, model có lineage | ✅ 23 model + sơ đồ lineage |
| Task 4: `dbt test` | ✅ 110 test + 1 cảnh báo |
| Task 5: load DuckDB → dashboard | ✅ `load_duckdb` + Streamlit |
| Giả lập đăng nhập tài khoản cá nhân | ⛔ không làm – chỉ lấy dữ liệu công khai |
| Ghim phiên bản thư viện (constraints) | ✅ mục 9 |
| Link cho người ngoài truy cập | ✅ Cloudflare Quick Tunnel (mục 8.6) |

**Mốc tiếp theo:** 07–13/12 nộp bản nháp · 21–27/12 bảo vệ. DAG để bật – mỗi ngày bật máy là thêm một ngày dữ liệu.

---

## 12. Hạn chế và hướng phát triển

**Hạn chế đã biết:**
- **Ít ngày dữ liệu** (4 ngày; 5 nguồn mới có từ 05/12); ngày máy tắt không lấy bù được vì web chỉ hiển thị giá hiện tại.
- **Không có số lượng đã bán** trên các web; Lotte có lượt xem và đánh giá.
- **Giá theo khu vực:** Lotte áp giá kho `vi-nsg`, GO! áp giá GO! An Lạc; các web còn lại là giá mặc định (chưa chọn địa chỉ giao).
- **GO! chậm** (~60–90 phút/lượt) và số sản phẩm dao động theo tốc độ máy chủ GO!: mỗi lần bấm "Xem thêm" chỉ thêm
  ~10–14 sản phẩm; API danh sách cần chữ ký bảo mật nên không gọi trực tiếp.
- **Kingfoodmart độ phủ ~71%:** trang ngừng tải tiếp trước khi đủ số sản phẩm web công bố.
- **Tách quy cách chưa trọn** ~1–4% mỗi siêu thị (tên không ghi khối lượng hoặc ghi kiểu hiếm).
- **Chưa ghép cùng một sản phẩm giữa các siêu thị** (mỗi web một kiểu mã) → so sánh theo nhóm bằng đơn giá trung vị;
  dashboard có ô tìm theo tên để so một sản phẩm cụ thể.
- **Link công khai đổi** mỗi lần bật lại tunnel và chỉ sống khi máy bật.

**Hướng phát triển:**
- Dashboard theo hướng công cụ BI: đăng nhập và phân quyền theo người dùng, bộ lọc chung cho mọi trang, người dùng tự
  chọn kiểu biểu đồ.
- Link cố định bằng tên miền riêng + lớp đăng nhập Cloudflare Access.
- Chạy trên máy chủ bật 24/7 để không mất ngày dữ liệu; triển khai bằng Kubernetes (vd. K3s) khi cần mở rộng.

---

## 13. Thuật ngữ

| Thuật ngữ | Giải thích ngắn |
|---|---|
| **ELT** | Extract (lấy) → Load (nạp nguyên trạng) → Transform (biến đổi trong database). Biến đổi **sau** khi nạp nên dữ liệu gốc luôn còn |
| **DAG** | Một luồng công việc trong Airflow: các task nối theo thứ tự + lịch chạy |
| **Mapped task** | Một task được nhân thành nhiều bản, vd. `crawl_site [8]` – mỗi web một bản |
| **Snapshot** | Ảnh chụp giá của một ngày; mỗi ngày một snapshot → so sánh được theo thời gian |
| **Idempotent** | Chạy lại nhiều lần cho cùng kết quả, không trùng dữ liệu |
| **Độ phủ** | Số sản phẩm lấy được / tổng số website công bố |
| **Headless browser** | Chrome chạy không giao diện, do Selenium điều khiển |
| **robots.txt** | File website công bố đường dẫn nào không cho máy tự động truy cập |
| **dbt model / seed / test** | Câu `select` dbt dựng thành view/bảng / bảng tra cứu từ file CSV / kiểm tra dữ liệu tự động |
| **Lineage** | Sơ đồ bảng nào được tạo từ bảng nào |
| **Nạp tăng dần (incremental)** | Mỗi lượt chỉ tính phần dữ liệu mới thay vì dựng lại toàn bộ |
| **Mô hình hình sao** | Bảng **fact** (giá mỗi sản phẩm mỗi ngày) ở giữa, nối tới các bảng **dim** (sản phẩm, web, nhóm, ngày) |
| **Đơn giá chuẩn** | Giá quy về cùng đơn vị (đ/kg, đ/lít, đ/đơn vị) để so sánh sản phẩm khác quy cách |
| **Trung vị** | Giá trị đứng giữa khi xếp thứ tự; ít bị kéo lệch bởi vài sản phẩm quá đắt / quá rẻ |
| **DuckDB** | Database dạng một file, đọc phân tích nhanh, không cần máy chủ – nguồn đọc cho dashboard |
| **Constraints** | File ghim đúng phiên bản mọi thư viện để build lại không tự nâng cấp |

# Hệ thống ELT thu thập giá thực phẩm & đồ uống

Thu thập tự động giá sản phẩm từ website siêu thị và chuỗi F&B (Bách Hóa Xanh, Lotte Mart, Lotteria)
bằng **Selenium**, điều phối bằng **Airflow**, lưu vào **PostgreSQL**; bước biến đổi dùng **dbt**,
bản sao phân tích là **DuckDB**. Toàn bộ chạy local bằng Docker Compose.

```
Website ──Selenium──► HTML gốc (data/raw/fnb) ──parse──► PostgreSQL raw ──dbt──► staging ► marts ──► DuckDB ► dashboard
          └──────────────────────── Airflow DAG crawl_fnb ────────────────────────┘          (đang làm)
```

## Cấu trúc thư mục

| Đường dẫn | Nội dung |
|---|---|
| `dags/dag_crawl_fnb.py` | DAG thu thập chính |
| `dags/dag_smoke_test.py` | DAG kiểm tra môi trường (PostgreSQL, DuckDB, dbt) – chạy tay |
| `plugins/fnb/` | Mã thu thập: mỗi website một file (`bachhoaxanh.py`, `lottemart.py`, `lotteria.py`) |
| `plugins/fnb/base.py` | Phần dùng chung: khuôn dữ liệu, đọc robots.txt, điều khiển trình duyệt |
| `plugins/fnb/categories.yaml` | Website nào thu thập danh mục nào |
| `plugins/fnb/warehouse.py` | Tạo bảng raw, nạp dữ liệu, ghi nhật ký |
| `dbt/` | Dự án dbt (staging / intermediate / marts) |
| `data/raw/fnb/` | HTML gốc theo ngày: `snapshot_date=YYYY-MM-DD/<web>/<danh mục>.html.gz` |
| `data/duckdb/` | File DuckDB |
| `docker-compose.yml`, `Dockerfile` | Các container và image Airflow |
| `.env` (không commit) | Mật khẩu – tạo từ `.env.example` |

`data/`, `logs/`, `.env`, `keys/` không đưa lên GitHub.

## Khởi động

1. Mở **Docker Desktop**, chờ *Engine running*.
2. PowerShell:
   ```powershell
   cd D:\kltn\elt-data-engineering-datn
   docker compose up -d      # lần đầu sẽ build image (vài phút)
   docker compose ps         # 4 container Up: postgres, airflow-scheduler, airflow-webserver, selenium
   ```
3. Airflow: <http://localhost:8080> – đăng nhập bằng `AIRFLOW_ADMIN_USER` / `AIRFLOW_ADMIN_PASSWORD` trong `.env`.
4. Tắt: `docker compose stop` (hoặc tắt máy). **Không dùng `docker compose down -v`** – lệnh này xóa toàn bộ dữ liệu.

| Container | Vai trò | Cổng trên máy |
|---|---|---|
| `elt-postgres` | Database `airflow` (lịch sử chạy) + `warehouse` (dữ liệu) | 5433 |
| `elt-airflow-webserver` | Giao diện Airflow | 8080 |
| `elt-airflow-scheduler` | Lập lịch và chạy task | – |
| `elt-selenium` | Chrome điều khiển từ xa | 4444 (xem trình duyệt: 7900) |

## DAG `crawl_fnb`

```
ensure_raw_tables → list_targets → crawl_site [mỗi web] → parse_load_site [mỗi web] → summarize
```

| Task | Việc làm |
|---|---|
| `ensure_raw_tables` | Tạo bảng raw nếu chưa có |
| `list_targets` | Đọc `categories.yaml`, bỏ (web, danh mục) đã thu thập hôm nay |
| `crawl_site` | Selenium mở từng danh mục, cuộn / bấm "Xem thêm" đến khi đủ, lưu HTML gốc |
| `parse_load_site` | Tách sản phẩm từ HTML đã lưu, nạp lại snapshot trong ngày, ghi nhật ký |
| `summarize` | In bảng tổng kết |

- **Lịch** `5 5-23 * * *`: chạy lúc 05:05, sau đó kiểm tra mỗi giờ; mỗi (web, danh mục) chỉ thu thập 1 lần/ngày.
- **Chạy tay**: nút ▶ → *Trigger DAG w/ config*, ví dụ `{"sites": ["lottemart"], "categories": ["thit_heo"]}`;
  thu thập lại dù hôm nay đã có: `{"force": true}`.
- **Thu thập lịch sự**: đọc robots.txt trước mỗi trang và chặn request ngầm bị cấm; nghỉ 3 giây giữa các trang;
  không đăng nhập, không vượt CAPTCHA.

| Website | Danh mục | Cách tải đủ | Độ phủ |
|---|---|---|---|
| Lotte Mart (kho `vi-nsg`) | 17 nhóm cha thực phẩm & đồ uống (~9.100 sản phẩm) | Cuộn đến khi đủ "N sản phẩm" | Tính được |
| Bách Hóa Xanh | 86 danh mục con đồ ăn uống (~2.200 sản phẩm) | Bấm "Xem thêm" đến khi hết | Web không ghi tổng số |
| Lotteria | Menu (9 nhóm món) | Một trang | Web không ghi tổng số |

Cột `category_group` gom danh mục của các web về 17 nhóm chuẩn (thịt, thủy sản, gia vị, gạo mì, bánh kẹo,
đồ uống...) để so sánh. Một lượt cào đủ mất khoảng 35–40 phút.

Danh mục không tải được (trang trống, hết giờ chờ, không tách được sản phẩm) được ghi `skipped` trong
`raw._ingestion_log` kèm lý do và bỏ qua, task vẫn thành công; lượt sau thử lại (tối đa 2 lần/ngày).
Task chỉ báo lỗi khi tất cả danh mục của một website đều không lấy được.

## Xem dữ liệu (DBeaver)

Kết nối PostgreSQL: host `localhost`, port `5433`, database `warehouse`,
user / mật khẩu = `WAREHOUSE_USER` / `WAREHOUSE_PASSWORD` trong `.env`.

| Bảng | Mỗi dòng là |
|---|---|
| `raw.fnb_product_snapshot` | Một sản phẩm, trên một web, trong một ngày (giá, giá gốc, % giảm, quy cách, đơn giá, khuyến mãi, đánh giá, lượt xem, nhóm món, `payload` gốc) |
| `raw._ingestion_log` | Một lần thu thập (web, danh mục): thời gian cào, số thẻ thấy, tổng web công bố, số dòng nạp, độ phủ, lỗi |

```sql
select snapshot_date, site, count(*) so_sp
from raw.fnb_product_snapshot group by 1, 2 order by 1, 2;
```

## Thêm danh mục / website

- **Danh mục**: thêm một dòng `{code, slug}` vào `plugins/fnb/categories.yaml`.
- **Website**: thêm module trong `plugins/fnb/` (có `SITE`, `ORIGIN`, `page_url`, `crawl`, `parse`),
  đăng ký trong `registry.py`, thêm khối trong `categories.yaml`.
- Sau khi sửa code trong `plugins/`: `docker compose restart airflow-scheduler airflow-webserver`
  (scheduler giữ code cũ trong bộ nhớ).

## Lưu ý vận hành

- DAG đang **tắt** thì các task còn lại của lượt đang chạy dở cũng **dừng** (ô màu nâu `scheduled`) – bật DAG lại để chạy tiếp.
- Ngày nào không bật Docker thì ngày đó không có dữ liệu; giá trên web không lấy bù được.
- `elt-selenium` chiếm khoảng 1 GB RAM khi chạy; chỉ mở được 1 trình duyệt cùng lúc.

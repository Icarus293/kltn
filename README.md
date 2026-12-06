# Hệ thống ELT thu thập và phân tích giá thực phẩm & đồ uống

> Đồ án tốt nghiệp – Ngô Anh Tuấn · Ngành Công nghệ dữ liệu · GVHD: ThS. Nguyễn Thái Anh

Hệ thống **tự động thu thập giá sản phẩm mỗi ngày** từ website của 5 siêu thị và 3 chuỗi F&B tại Việt Nam,
lưu trữ – biến đổi theo mô hình **ELT** và hiển thị trên **dashboard** để so sánh giá, theo dõi khuyến mãi và biến
động giá. Toàn bộ chạy bằng **Docker**, điều phối bằng **Apache Airflow**, không cần thao tác tay.

## Điểm nổi bật

- **8 website, ~33.600 sản phẩm/ngày:** Bách Hóa Xanh, Lotte Mart, Co.op Online, Kingfoodmart, Siêu thị GO!,
  Lotteria, Domino's Pizza, The Coffee House – 184 danh mục.
- **Thu thập bằng Selenium:** xử lý trang cần chạy JavaScript (cuộn trang, bấm "Xem thêm", chọn siêu thị),
  3 website chạy song song.
- **Thu thập có trách nhiệm:** tuân thủ robots.txt (kể cả request ngầm), nghỉ giữa các trang, chỉ lấy dữ liệu công
  khai – không đăng nhập, không vượt CAPTCHA.
- **dbt 4 tầng** (raw → staging → intermediate → marts): 23 model, **111 kiểm tra chất lượng** tự động,
  sơ đồ lineage.
- **Đơn giá chuẩn:** tự tách quy cách từ tên sản phẩm (`Lốc 24 lon 320ml`, `Thùng 48x110ml`...) để so sánh giá theo
  đ/kg, đ/lít giữa các siêu thị.
- **Dashboard Streamlit 6 trang:** tổng quan, so sánh siêu thị, khuyến mãi, biến động giá, menu F&B, chất lượng pipeline.
- **Tái lập được:** khóa phiên bản toàn bộ thư viện (constraints), image được quét lỗ hổng bảo mật.

## Kiến trúc

```mermaid
flowchart LR
    WEB["8 website<br/>siêu thị + F&B"] -->|Selenium| CRAWL["Airflow<br/>crawl → parse"]
    CRAWL --> RAW[("PostgreSQL<br/>raw")]
    RAW -->|dbt run + test| MART[("staging → intermediate<br/>→ marts")]
    MART -->|load_duckdb| DUCK[("DuckDB")]
    DUCK --> DASH["Dashboard<br/>Streamlit"]
```

Luồng 5 bước chạy tự động lúc 05:05 mỗi ngày:

| # | Bước | Công cụ |
|---|---|---|
| 1 | Thu thập trang web, lưu HTML gốc | Airflow + Selenium |
| 2 | Tách sản phẩm, nạp vào tầng raw | Python + PostgreSQL |
| 3 | Biến đổi: staging → intermediate → marts | dbt |
| 4 | Kiểm tra chất lượng dữ liệu | dbt test |
| 5 | Chép tầng marts sang DuckDB cho dashboard | DuckDB + Streamlit |

## Công nghệ

| Thành phần | Công nghệ |
|---|---|
| Điều phối | Apache Airflow 2.10.5 |
| Thu thập | Selenium Grid 4 (Chrome headless) |
| Kho dữ liệu | PostgreSQL 16 |
| Biến đổi & kiểm thử | dbt 1.10 |
| Phân tích / phục vụ | DuckDB |
| Dashboard | Streamlit + ECharts |
| Triển khai | Docker Compose, Cloudflare Tunnel |

## Chạy thử

Yêu cầu: Docker Desktop.

```bash
cd elt-data-engineering-datn/docker
cp .env.example .env        # điền mật khẩu
docker compose up -d
```

| Giao diện | Địa chỉ |
|---|---|
| Airflow | http://localhost:8080 |
| Dashboard | http://localhost:8501 |

## Cấu trúc repo

| Thư mục | Nội dung |
|---|---|
| [`elt-data-engineering-datn/`](elt-data-engineering-datn/) | Mã nguồn: Docker, DAG Airflow, crawler, dbt, dashboard – **[tài liệu chi tiết](elt-data-engineering-datn/README.md)** |
| [`tai_lieu_DATN/`](tai_lieu_DATN/) | Tài liệu đồ án: đề cương, hình, biểu mẫu |

## Tác giả

**Ngô Anh Tuấn** – Đồ án tốt nghiệp, ngành Công nghệ dữ liệu.

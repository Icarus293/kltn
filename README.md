# Đồ án tốt nghiệp – Hệ thống ELT thu thập giá thực phẩm & đồ uống

Thu thập giá sản phẩm từ 5 siêu thị và 3 chuỗi F&B, xử lý qua Airflow + Selenium → PostgreSQL → dbt → DuckDB,
hiển thị trên dashboard Streamlit. Toàn bộ chạy bằng Docker.

## Xem trực tiếp

| | Link | Ghi chú |
|---|---|---|
| Dashboard | https://remark-collaborative-roger-map.trycloudflare.com | không cần đăng nhập |
| Airflow | https://remaining-vote-watch-blonde.trycloudflare.com | tài khoản dành cho người xem được gửi riêng |

Link tạo ngày 06/12/2026 bằng Cloudflare Quick Tunnel: chỉ mở được khi máy chạy project đang bật, và **đổi mỗi lần
bật lại tunnel**. Cách bật / lấy link mới: mục 7.5 trong [README chi tiết](elt-data-engineering-datn/README.md).

## Cấu trúc repo

| Thư mục | Nội dung |
|---|---|
| [`elt-data-engineering-datn/`](elt-data-engineering-datn/) | Mã nguồn hệ thống: Docker, Airflow DAG, bộ cào, dbt, dashboard – xem [README chi tiết](elt-data-engineering-datn/README.md) |
| [`tai_lieu_DATN/`](tai_lieu_DATN/) | Tài liệu đồ án: đề cương, hình, biểu mẫu của Khoa |

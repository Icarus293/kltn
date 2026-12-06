# Dashboard Streamlit: chỉ ĐỌC file DuckDB do task load_duckdb (DAG crawl_fnb) ghi ra.
# Build context = thư mục gốc project (xem docker-compose.yml); code dashboard ở dashboard/.
FROM python:3.12-slim

# Vá bảo mật gói hệ điều hành (Debian) có sẵn bản sửa – vd. openssl, libzstd (quét bằng Trivy).
# Không cài thêm gói nào; xóa cache apt để image không phình to.
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && apt-get clean && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY docker/dashboard/requirements.txt docker/dashboard/constraints.txt ./
# constraints.txt khóa đúng phiên bản mọi gói (không tự nâng cấp khi build lại)
RUN pip install --no-cache-dir -r requirements.txt -c constraints.txt

# code dashboard (khi chạy bằng docker compose, thư mục dashboard/ còn được mount đè lên /app để sửa là thấy ngay)
COPY dashboard/ ./
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')"
CMD ["streamlit", "run", "streamlit_app.py", "--server.port=8501", "--server.address=0.0.0.0"]

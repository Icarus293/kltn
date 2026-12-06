# Dashboard Streamlit: chỉ ĐỌC file DuckDB do task load_duckdb (DAG crawl_fnb) ghi ra.
FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt constraints.txt ./
# constraints.txt khóa đúng phiên bản mọi gói (không tự nâng cấp khi build lại)
RUN pip install --no-cache-dir -r requirements.txt -c constraints.txt

COPY . .
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')"
CMD ["streamlit", "run", "streamlit_app.py", "--server.port=8501", "--server.address=0.0.0.0"]

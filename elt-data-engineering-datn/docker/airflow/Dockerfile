# =============================================================================
#  Airflow image cho elt-data-engineering-datn (build context = thư mục gốc project, xem docker-compose.yml)
#  - Python 3.12 (khớp với Python local 3.12.x)
#  - Lib cho Airflow (Google Drive, API, DuckDB) cài vào env chính, có constraints
#  - dbt cài trong virtualenv riêng (/opt/dbt_venv) để không xung đột dependency
#    với Airflow; lệnh `dbt` vẫn gọi trực tiếp được nhờ symlink.
# =============================================================================
ARG AIRFLOW_VERSION=2.10.5
ARG PYTHON_VERSION=3.12
FROM apache/airflow:${AIRFLOW_VERSION}-python${PYTHON_VERSION}

# ARG phải khai báo lại sau FROM để dùng được trong các stage bên dưới
ARG AIRFLOW_VERSION=2.10.5
ARG PYTHON_VERSION=3.12

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

USER root
# git: cần cho `dbt deps`; build-essential/libpq-dev: build lib có C-extension
RUN apt-get update && apt-get install -y --no-install-recommends \
      git build-essential libpq-dev curl ca-certificates \
  && apt-get clean && rm -rf /var/lib/apt/lists/*

# ---- dbt trong virtualenv riêng --------------------------------------------
# constraints-dbt.txt khóa đúng phiên bản dbt + phụ thuộc (không tự nâng cấp khi build lại)
COPY docker/airflow/requirements-dbt.txt docker/airflow/constraints-dbt.txt /tmp/
RUN python -m venv /opt/dbt_venv \
  && /opt/dbt_venv/bin/pip install --no-cache-dir --upgrade pip \
  && /opt/dbt_venv/bin/pip install --no-cache-dir -r /tmp/requirements-dbt.txt -c /tmp/constraints-dbt.txt \
  && ln -s /opt/dbt_venv/bin/dbt /usr/local/bin/dbt \
  && rm /tmp/requirements-dbt.txt /tmp/constraints-dbt.txt

USER airflow

# ---- Lib Python cho Airflow, khóa phiên bản bằng constraints.txt trong repo ---------
# constraints.txt chốt từ môi trường đang chạy ổn (dựa trên constraints chính thức của Airflow 2.10.5 /
# Python 3.12, cộng các gói riêng như selenium, gspread) -> build lại luôn ra đúng các bản này,
# không phụ thuộc file tải từ internet lúc build.
COPY docker/airflow/requirements.txt docker/airflow/constraints.txt /opt/airflow/
RUN pip install --no-cache-dir \
      "apache-airflow==${AIRFLOW_VERSION}" \
      -r /opt/airflow/requirements.txt \
      --constraint /opt/airflow/constraints.txt

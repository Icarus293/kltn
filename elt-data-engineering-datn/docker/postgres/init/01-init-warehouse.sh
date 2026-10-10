#!/bin/bash
# Chạy 1 lần khi volume Postgres còn trống: tạo user + database `warehouse`
# (tách riêng khỏi metadata DB của Airflow) và các schema theo layer.
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    CREATE USER ${WAREHOUSE_USER} WITH PASSWORD '${WAREHOUSE_PASSWORD}';
    CREATE DATABASE ${WAREHOUSE_DB} OWNER ${WAREHOUSE_USER};
EOSQL

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$WAREHOUSE_DB" <<-EOSQL
    CREATE SCHEMA IF NOT EXISTS raw     AUTHORIZATION ${WAREHOUSE_USER};
    CREATE SCHEMA IF NOT EXISTS staging AUTHORIZATION ${WAREHOUSE_USER};
    CREATE SCHEMA IF NOT EXISTS marts   AUTHORIZATION ${WAREHOUSE_USER};
EOSQL

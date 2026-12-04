"""Chép tầng marts (PostgreSQL) sang một file DuckDB làm nguồn đọc cho dashboard.

- Dùng extension `postgres` của DuckDB: đọc thẳng bảng PostgreSQL, giữ kiểu dữ liệu, không qua pandas.
- Ghi ra file tạm rồi mới thay file chính (os.replace): dashboard không bao giờ đọc phải file đang ghi dở;
  lỗi giữa chừng thì file cũ vẫn nguyên.
- Đối soát số dòng từng bảng giữa PostgreSQL và DuckDB; lệch là báo lỗi.
- Bảng `_meta` ghi thời điểm chép và số dòng từng bảng (dashboard hiện "dữ liệu cập nhật lúc ...").
"""

import os
from datetime import datetime, timezone


def _libpq_dsn(host, port, dbname, user, password) -> str:
    def q(v) -> str:  # giá trị libpq trong nháy đơn, escape \ và '
        return "'" + str(v).replace("\\", "\\\\").replace("'", "\\'") + "'"

    return f"host={q(host)} port={q(port)} dbname={q(dbname)} user={q(user)} password={q(password)}"


def export_schema(conn_params: dict, path: str, schema: str = "marts") -> dict[str, int]:
    """Chép mọi bảng của `schema` sang file DuckDB `path`. Trả {tên bảng: số dòng}."""
    import duckdb

    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    if os.path.exists(tmp):
        os.remove(tmp)

    counts: dict[str, int] = {}
    con = duckdb.connect(tmp)
    try:
        con.execute("INSTALL postgres; LOAD postgres;")
        dsn = _libpq_dsn(**conn_params).replace("'", "''")  # chuỗi SQL: nháy đơn nhân đôi
        con.execute(f"ATTACH '{dsn}' AS pg (TYPE postgres, READ_ONLY)")
        tables = [r[0] for r in con.execute(
            "select table_name from postgres_query('pg', "
            f"'select table_name from information_schema.tables "
            f"where table_schema = ''{schema}'' and table_type = ''BASE TABLE'' order by 1')"
        ).fetchall()]
        if not tables:
            raise ValueError(f"Schema {schema} trong PostgreSQL không có bảng nào – dbt run đã chạy chưa?")

        con.execute(f"create schema {schema}")
        for t in tables:
            con.execute(f"create table {schema}.{t} as select * from pg.{schema}.{t}")
            src = con.execute(f"select count(*) from pg.{schema}.{t}").fetchone()[0]
            dst = con.execute(f"select count(*) from {schema}.{t}").fetchone()[0]
            if src != dst:
                raise ValueError(f"Đối soát lệch {schema}.{t}: PostgreSQL {src} dòng, DuckDB {dst} dòng")
            counts[t] = dst

        exported_at = datetime.now(timezone.utc)
        con.execute("create table _meta (table_name varchar, row_count bigint, exported_at timestamptz)")
        con.executemany("insert into _meta values (?, ?, ?)",
                        [(f"{schema}.{t}", n, exported_at) for t, n in counts.items()])
        con.execute("DETACH pg")
    finally:
        con.close()

    os.replace(tmp, path)
    return counts

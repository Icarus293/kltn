-- Nhật ký thu thập: dùng để theo dõi chất lượng nguồn (độ phủ, thời gian cào, danh mục bị bỏ qua).
select
    run_id,
    snapshot_date,
    site,
    category                                as category_code,
    category_group,
    status,
    status = 'success'                      as is_success,
    started_at,
    finished_at,
    crawl_seconds,
    actions                                 as scroll_or_click_count,
    items_seen,
    offer_count,
    rows_extracted,
    rows_loaded,
    coverage_pct,
    raw_file,
    error                                   as error_message
from {{ source('raw', '_ingestion_log') }}

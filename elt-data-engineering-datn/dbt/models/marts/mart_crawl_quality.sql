-- Theo dõi chất lượng thu thập mỗi ngày theo website (grain: snapshot_date x site):
-- số danh mục thành công / bị bỏ qua / lỗi, số dòng nạp, độ phủ và thời gian cào.
-- Một danh mục có thể được thử nhiều lần trong ngày (DAG chạy lại mỗi giờ): lấy lần thử cuối cùng.
with latest_attempt as (
    select
        *,
        row_number() over (partition by snapshot_date, site, category_code
                           order by started_at desc nulls last) as rn
    from {{ ref('stg_ingestion_log') }}
),

attempts as (
    select snapshot_date, site, count(*) as attempt_count
    from {{ ref('stg_ingestion_log') }}
    group by snapshot_date, site
)

select
    l.snapshot_date,
    l.site,
    s.site_name,
    count(*)                                                    as category_count,
    count(*) filter (where l.status = 'success')                as success_count,
    count(*) filter (where l.status = 'skipped')                as skipped_count,
    count(*) filter (where l.status = 'failed')                 as failed_count,
    round(100.0 * count(*) filter (where l.status = 'success') / count(*), 1)
                                                                as success_rate_pct,
    sum(l.rows_loaded) filter (where l.status = 'success')      as rows_loaded,
    round(avg(l.coverage_pct) filter (where l.status = 'success'), 1)
                                                                as avg_coverage_pct,
    min(l.coverage_pct) filter (where l.status = 'success')     as min_coverage_pct,
    round(sum(l.crawl_seconds) / 60.0, 1)                       as crawl_minutes,
    max(a.attempt_count)                                        as attempt_count,
    min(l.started_at)                                           as first_started_at,
    max(l.finished_at)                                          as last_finished_at
from latest_attempt l
join attempts a on a.snapshot_date = l.snapshot_date and a.site = l.site
join {{ ref('dim_site') }} s on s.site = l.site
where l.rn = 1
group by l.snapshot_date, l.site, s.site_name

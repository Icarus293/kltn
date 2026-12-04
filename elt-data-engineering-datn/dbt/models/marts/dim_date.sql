-- Lịch các ngày từ ngày thu thập đầu tiên đến ngày mới nhất (kể cả ngày máy tắt, không có dữ liệu).
with bounds as (
    select min(snapshot_date) as d_from, max(snapshot_date) as d_to
    from {{ source('raw', 'fnb_product_snapshot') }}
),

days as (
    select generate_series(d_from, d_to, interval '1 day')::date as date_day
    from bounds
),

collected as (
    select distinct snapshot_date from {{ source('raw', 'fnb_product_snapshot') }}
)

select
    d.date_day,
    extract(year from d.date_day)::int                      as year,
    extract(month from d.date_day)::int                     as month,
    extract(day from d.date_day)::int                       as day,
    extract(isodow from d.date_day)::int                    as iso_weekday,     -- 1 = thứ Hai ... 7 = Chủ nhật
    (array['Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy', 'Chủ nhật'])
        [extract(isodow from d.date_day)::int]              as weekday_name,
    extract(isodow from d.date_day) in (6, 7)               as is_weekend,
    extract(week from d.date_day)::int                      as iso_week,
    to_char(d.date_day, 'DD/MM/YYYY')                       as date_label,
    c.snapshot_date is not null                             as has_data
from days d
left join collected c on c.snapshot_date = d.date_day

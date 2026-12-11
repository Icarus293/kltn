-- Mỗi đợt khuyến mãi của một sản phẩm siêu thị (grain: product_key x promo_start_date).
-- Đợt = chuỗi các lần thu thập liên tiếp có giảm giá (tách sẵn trong mart_promotion).
-- Hai cờ "bị cắt" để không đọc sai độ dài khi chuỗi dữ liệu còn ngắn:
--   started_before_tracking: đợt đã có từ lần đầu thấy sản phẩm -> không biết ngày bắt đầu thật;
--   is_ongoing: lần thu thập gần nhất vẫn đang giảm -> chưa biết ngày kết thúc.
-- Chỉ đợt có đủ cả hai đầu (is_complete) mới dùng để tính số ngày khuyến mãi kéo dài.
with ep as (
    select
        product_key,
        promo_start_date,
        -- tên / nhóm hàng có thể đổi giữa các ngày trong một đợt: lấy giá trị của lần thu thập mới nhất
        (array_agg(site           order by snapshot_date desc))[1]  as site,
        (array_agg(site_name      order by snapshot_date desc))[1]  as site_name,
        (array_agg(category_group order by snapshot_date desc))[1]  as category_group,
        (array_agg(category_name  order by snapshot_date desc))[1]  as category_name,
        (array_agg(product_name   order by snapshot_date desc))[1]  as product_name,
        max(snapshot_date)   as last_discount_date,
        count(*)             as n_snapshots,
        max(discount_pct)    as max_discount_pct,
        min(price_vnd)       as min_price_vnd,
        max(list_price_vnd)  as list_price_vnd
    from {{ ref('mart_promotion') }}
    group by product_key, promo_start_date
),

life as (
    select product_key, min(snapshot_date) as first_seen, max(snapshot_date) as last_seen
    from {{ ref('fct_price_daily') }}
    group by product_key
),

after_ep as (   -- lần thu thập đầu tiên sau đợt (sản phẩm đã hết giảm giá)
    select ep.product_key, ep.promo_start_date, min(f.snapshot_date) as end_seen_date
    from ep
    join {{ ref('fct_price_daily') }} f
      on f.product_key = ep.product_key and f.snapshot_date > ep.last_discount_date
    group by 1, 2
)

select
    ep.*,
    a.end_seen_date,
    ep.promo_start_date = l.first_seen                                         as started_before_tracking,
    ep.last_discount_date = l.last_seen                                        as is_ongoing,
    ep.promo_start_date > l.first_seen and ep.last_discount_date < l.last_seen as is_complete,
    -- số ngày chắc chắn đang giảm giá (từ ngày bắt đầu tới lần cuối còn thấy giảm, tính cả hai đầu)
    ep.last_discount_date - ep.promo_start_date + 1                            as duration_days
from ep
join life l on l.product_key = ep.product_key
left join after_ep a on a.product_key = ep.product_key and a.promo_start_date = ep.promo_start_date

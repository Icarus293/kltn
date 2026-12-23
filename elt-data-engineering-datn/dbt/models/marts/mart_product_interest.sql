-- Mức độ quan tâm của khách (grain: snapshot_date x product_key), chỉ Lotte Mart: web công khai LƯỢT XEM CỘNG DỒN
-- của từng sản phẩm (view_count) -> hiệu số giữa hai lần thu thập / số ngày = lượt xem mỗi ngày.
-- Các web khác không công bố lượt xem hay số đã bán. Lượt xem là của toàn web Lotte Mart, không riêng kho vi-nsg.
with v as (
    select
        snapshot_date,
        product_key,
        site,
        category_group,
        price_vnd,
        discount_pct,
        is_discounted,
        rating,
        rating_count,
        view_count,
        lag(view_count)    over w as prev_view_count,
        lag(snapshot_date) over w as prev_snapshot_date
    from {{ ref('fct_price_daily') }}
    where site = 'lottemart'
      and view_count is not null
    window w as (partition by product_key order by snapshot_date)
)

select
    snapshot_date,
    product_key,
    site,
    category_group,
    price_vnd,
    discount_pct,
    is_discounted,
    rating,
    rating_count,
    view_count,
    prev_snapshot_date,
    -- lượt xem giảm (web đặt lại bộ đếm) -> không tính
    case when view_count >= prev_view_count
         then round((view_count - prev_view_count)::numeric / (snapshot_date - prev_snapshot_date), 1)
    end                                                    as views_per_day
from v

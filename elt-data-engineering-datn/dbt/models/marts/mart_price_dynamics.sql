-- Nhịp độ thay đổi giá mỗi ngày theo siêu thị (grain: snapshot_date x site): bao nhiêu sản phẩm đổi giá,
-- bắt đầu / hết khuyến mãi so với ngày liền trước. Dùng để thấy "lịch" đổi chương trình khuyến mãi của từng chuỗi.
-- Chỉ so các sản phẩm có lần thu thập liền trước đúng 1 ngày: ngày website thiếu dữ liệu (hoặc máy tắt) không bị
-- tính dồn thay đổi của nhiều ngày vào một ngày.
with f as (
    select *, days_since_prev = 1 as is_compared
    from {{ ref('fct_price_daily') }}
)

select
    snapshot_date,
    site,
    count(*)                                                                               as n_products,
    count(*) filter (where is_discounted)                                                  as n_discounted,
    count(*) filter (where is_compared)                                                    as n_compared,
    count(*) filter (where is_compared and price_change_type in ('tang_gia', 'giam_gia'))  as n_price_changed,
    count(*) filter (where is_compared and price_change_type = 'tang_gia')                 as n_price_up,
    count(*) filter (where is_compared and price_change_type = 'giam_gia')                 as n_price_down,
    count(*) filter (where is_compared and promo_change_type = 'bat_dau_khuyen_mai')       as n_promo_start,
    count(*) filter (where is_compared and promo_change_type = 'het_khuyen_mai')           as n_promo_end,
    round(100.0 * count(*) filter (where is_discounted) / count(*), 1)                     as pct_discounted,
    round(100.0 * count(*) filter (where is_compared and price_change_type in ('tang_gia', 'giam_gia'))
          / nullif(count(*) filter (where is_compared), 0), 1)                             as pct_price_changed,
    round(100.0 * count(*) filter (where is_compared and promo_change_type = 'bat_dau_khuyen_mai')
          / nullif(count(*) filter (where is_compared), 0), 1)                             as pct_promo_start,
    round(100.0 * count(*) filter (where is_compared and promo_change_type = 'het_khuyen_mai')
          / nullif(count(*) filter (where is_compared), 0), 1)                             as pct_promo_end
from f
group by snapshot_date, site

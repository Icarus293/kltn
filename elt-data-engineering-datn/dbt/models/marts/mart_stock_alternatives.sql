-- Kết hợp tín hiệu: sản phẩm HẾT HÀNG ở một siêu thị, nơi khác CÒN BÁN đúng sản phẩm đó (cùng nhóm ở mart_product_match)
-- vào cùng ngày, giá bao nhiêu (grain: snapshot_date x product_key x alt_product_key).
--   - Nơi khác "còn bán" = có mặt trên trang ngày đó và không mang nhãn hết hàng. Bách Hóa Xanh / GO! không hiện nhãn
--     (hàng hết thường bị ẩn) nên có mặt được coi là còn bán; alt_stock_known = false để ghi rõ điều này.
--   - Chênh giá so theo đơn giá chuẩn (đ/kg, đ/lít...) khi cả hai có, để quy cách lệch ±5% không làm sai; không có thì
--     so giá bán.
--   - alt_rank = 1: nơi bán rẻ nhất trong các nơi còn hàng.
with matched as (
    select product_key, group_id from {{ ref('mart_product_match') }}
),

oos as (
    select
        s.snapshot_date, s.product_key, s.site, s.category_group, s.stock_change, s.oos_since, s.oos_streak,
        f.price_vnd, f.std_unit_price_vnd, f.std_unit, m.group_id
    from {{ ref('mart_stock_status') }} s
    join matched m using (product_key)
    join {{ ref('fct_price_daily') }} f
      on f.snapshot_date = s.snapshot_date and f.product_key = s.product_key
    where s.is_out_of_stock
),

alt as (
    select
        f.snapshot_date, f.product_key, f.site, f.price_vnd, f.discount_pct, f.is_discounted,
        f.std_unit_price_vnd, f.std_unit, m.group_id,
        ss.is_out_of_stock
    from {{ ref('fct_price_daily') }} f
    join matched m using (product_key)
    left join {{ ref('mart_stock_status') }} ss
      on ss.snapshot_date = f.snapshot_date and ss.product_key = f.product_key
)

select
    o.snapshot_date,
    o.product_key,
    o.site,
    o.category_group,
    o.group_id,
    o.stock_change,
    o.oos_since,
    o.oos_streak,
    o.price_vnd,
    a.product_key                                         as alt_product_key,
    a.site                                                as alt_site,
    a.price_vnd                                           as alt_price_vnd,
    a.discount_pct                                        as alt_discount_pct,
    a.is_discounted                                       as alt_is_discounted,
    a.is_out_of_stock is not null                         as alt_stock_known,
    round(100.0 * case
        when o.std_unit = a.std_unit and o.std_unit_price_vnd > 0 and a.std_unit_price_vnd > 0
             then (a.std_unit_price_vnd - o.std_unit_price_vnd) / o.std_unit_price_vnd
        else (a.price_vnd - o.price_vnd)::numeric / nullif(o.price_vnd, 0)
    end, 1)                                               as price_diff_pct,
    row_number() over (partition by o.snapshot_date, o.product_key
                       order by coalesce(a.std_unit_price_vnd, a.price_vnd), a.site) as alt_rank
from oos o
join alt a
  on a.group_id = o.group_id
 and a.snapshot_date = o.snapshot_date
 and a.site <> o.site
where not coalesce(a.is_out_of_stock, false)

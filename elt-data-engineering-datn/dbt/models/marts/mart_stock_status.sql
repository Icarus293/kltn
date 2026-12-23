-- Tình trạng còn / hết hàng của từng sản phẩm mỗi ngày (grain: snapshot_date x product_key).
-- Chỉ gồm các web hiện nhãn hết hàng ngay trên trang danh mục: Co.op Online (cờ out_of_stock), Kingfoodmart
-- ("Hết hàng"), Lotte Mart ("Tạm hết hàng", có từ 16/12/2026). Bách Hóa Xanh và GO! không hiện nhãn – sản phẩm hết
-- hàng thường bị ẩn khỏi trang, xem mart_assortment_change.
-- Hết hàng tính theo cửa hàng / kho cố định mà hệ thống chọn (Co.op, Lotte vi-nsg), không phải toàn chuỗi.
with signal as (
    -- Lotte có sản phẩm nằm ở 2 danh mục -> gộp về 1 dòng
    select snapshot_date, product_key, bool_or(is_out_of_stock) as is_out_of_stock
    from (
        select snapshot_date, product_key, is_out_of_stock from {{ ref('stg_coop__products') }}
        union all
        select snapshot_date, product_key, is_out_of_stock from {{ ref('stg_kfm__products') }}
        union all
        select snapshot_date, product_key, is_out_of_stock from {{ ref('stg_lotte__products') }}
    ) s
    where is_out_of_stock is not null
    group by 1, 2
),

joined as (
    select
        f.snapshot_date,
        f.product_key,
        f.site,
        f.category_group,
        f.price_vnd,
        f.discount_pct,
        s.is_out_of_stock
    from {{ ref('fct_price_daily') }} f
    join signal s
      on s.snapshot_date = f.snapshot_date
     and s.product_key = f.product_key
),

-- gaps-and-islands: các lần thu thập liên tiếp cùng trạng thái của một sản phẩm thành một đoạn
islands as (
    select
        *,
        lag(is_out_of_stock) over (partition by product_key order by snapshot_date)            as prev_is_out_of_stock,
        row_number() over (partition by product_key order by snapshot_date)
      - row_number() over (partition by product_key, is_out_of_stock order by snapshot_date) as grp
    from joined
),

final as (
    select
        snapshot_date,
        product_key,
        site,
        category_group,
        price_vnd,
        discount_pct,
        is_out_of_stock,
        prev_is_out_of_stock,                               -- trạng thái ở lần thu thập trước của chính sản phẩm
        case when is_out_of_stock and prev_is_out_of_stock = false then 'vua_het'
             when not is_out_of_stock and prev_is_out_of_stock      then 'co_hang_lai'
        end                                                                                   as stock_change,
        case when is_out_of_stock
             then min(snapshot_date) over (partition by product_key, is_out_of_stock, grp) end as oos_since,
        case when is_out_of_stock
             then count(*) over (partition by product_key, is_out_of_stock, grp
                                 order by snapshot_date) end                                  as oos_streak,
        min(snapshot_date) over (partition by site)                                           as site_first_date
    from islands
)

-- Phân loại hết hàng. Web hiện CẢ danh mục của chuỗi nhưng tình trạng hàng của MỘT cửa hàng -> nhiều sản phẩm mang
-- nhãn hết hàng suốt kỳ vì cửa hàng đó không kinh doanh. Tách để chỉ số "đứt hàng" không bị lẫn:
--   keo_dai : hết >= {{ var('stock_long_streak', 7) }} lần thu thập liên tiếp, hoặc đã hết ngay từ ngày bắt đầu theo dõi
--             (không biết hết từ bao giờ) -> nhiều khả năng cửa hàng không kinh doanh
--   tam_thoi: còn lại – đứt hàng tạm thời
select
    snapshot_date, product_key, site, category_group, price_vnd, discount_pct,
    is_out_of_stock, prev_is_out_of_stock, stock_change, oos_since, oos_streak,
    case when is_out_of_stock then
        case when oos_streak >= {{ var('stock_long_streak', 7) }} or oos_since = site_first_date then 'keo_dai'
             else 'tam_thoi' end
    end                                                                                       as oos_type
from final

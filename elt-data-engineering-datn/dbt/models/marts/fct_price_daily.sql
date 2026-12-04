-- Bảng sự kiện: giá của mỗi sản phẩm siêu thị mỗi ngày thu thập (grain: snapshot_date x product_key).
-- Khóa nối: product_key -> dim_product, site -> dim_site, category_group -> dim_category,
-- snapshot_date -> dim_date.
select
    p.snapshot_date,
    p.product_key,
    p.site,
    p.category_group,

    p.price_vnd,
    p.list_price_vnd,
    p.discount_vnd,
    p.discount_pct,
    p.is_discounted,
    p.is_flash_sale,
    p.purchase_limit,
    p.remaining_slots,

    p.std_unit_price_vnd,
    p.std_unit_list_price_vnd,
    p.std_unit,

    c.prev_snapshot_date,
    c.days_since_prev,
    c.prev_price_vnd,
    c.price_change_vnd,
    c.price_change_pct,
    c.price_change_type,
    c.promo_change_type,

    p.rating,
    p.rating_count,
    p.view_count,
    p.loaded_at
from {{ ref('int_product_pack_parsed') }} p
join {{ ref('int_price_changes') }} c
  on c.snapshot_date = p.snapshot_date
 and c.product_key = p.product_key

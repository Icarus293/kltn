-- So sánh các siêu thị theo nhóm danh mục mỗi ngày (grain: snapshot_date x site x category_group):
-- độ rộng chủng loại, mức khuyến mãi, đơn giá trung vị (đ/kg, đ/lít; chỉ khi là đơn vị chủ đạo của nhóm)
-- và số sản phẩm đổi giá.
-- Dùng trung vị thay vì trung bình vì giá trong một nhóm rất lệch (vd. thịt bò nhập khẩu vs. thịt heo).
with f as (
    select * from {{ ref('fct_price_daily') }}
),

agg as (
    select
        snapshot_date,
        site,
        category_group,
        count(*)                                                        as product_count,
        count(*) filter (where is_discounted)                           as discounted_count,
        count(*) filter (where is_flash_sale)                           as flash_sale_count,
        round(avg(discount_pct) filter (where is_discounted), 1)        as avg_discount_pct,
        max(discount_pct)                                               as max_discount_pct,
        percentile_cont(0.5) within group (order by price_vnd)          as median_price_vnd,
        percentile_cont(0.5) within group (order by std_unit_price_vnd)
            filter (where std_unit = 'kg')                              as median_price_per_kg,
        percentile_cont(0.5) within group (order by std_unit_price_vnd)
            filter (where std_unit = 'lít')                             as median_price_per_litre,
        count(*) filter (where std_unit = 'kg')                         as kg_count,
        count(*) filter (where std_unit = 'lít')                        as litre_count,
        count(*) filter (where std_unit is not null)                    as unit_priced_count,
        count(*) filter (where price_change_type = 'tang_gia')          as price_up_count,
        count(*) filter (where price_change_type = 'giam_gia')          as price_down_count,
        count(*) filter (where price_change_type = 'moi_xuat_hien')     as new_product_count,
        round(avg(price_change_pct) filter (where price_change_type in ('tang_gia', 'giam_gia')), 1)
                                                                        as avg_change_pct
    from f
    group by snapshot_date, site, category_group
)

select
    a.snapshot_date,
    a.site,
    s.site_name,
    a.category_group,
    c.category_name,
    c.sector,
    c.sort_order,
    a.product_count,
    a.discounted_count,
    round(100.0 * a.discounted_count / a.product_count, 1)              as discounted_share_pct,
    a.flash_sale_count,
    a.avg_discount_pct,
    a.max_discount_pct,
    round(a.median_price_vnd)                                           as median_price_vnd,
    -- Đơn giá đ/kg (đ/lít) chỉ có nghĩa khi đa số sản phẩm của nhóm bán theo đơn vị đó: nhóm đồ uống có vài
    -- sản phẩm dạng bột tính theo kg, nếu lấy trung vị của vài sản phẩm đó sẽ ra "đồ uống 400.000 đ/kg".
    -- Điều kiện: ít nhất 5 sản phẩm và chiếm từ một nửa số sản phẩm của nhóm tại siêu thị đó.
    case when a.kg_count >= 5 and a.kg_count * 2 >= a.product_count
         then round(a.median_price_per_kg) end                         as median_price_per_kg,
    case when a.litre_count >= 5 and a.litre_count * 2 >= a.product_count
         then round(a.median_price_per_litre) end                      as median_price_per_litre,
    a.kg_count,
    a.litre_count,
    round(100.0 * a.unit_priced_count / a.product_count, 1)             as unit_priced_share_pct,
    a.price_up_count,
    a.price_down_count,
    a.new_product_count,
    a.avg_change_pct
from agg a
join {{ ref('dim_site') }} s on s.site = a.site
join {{ ref('dim_category') }} c on c.category_group = a.category_group

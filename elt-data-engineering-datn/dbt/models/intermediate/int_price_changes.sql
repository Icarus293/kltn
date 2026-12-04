-- So mỗi sản phẩm với lần thu thập trước đó của chính nó (không mặc định là "hôm qua": máy có ngày tắt).
with ordered as (
    select
        snapshot_date, site, product_key, product_name, category_group,
        price_vnd, list_price_vnd, discount_pct, is_discounted, is_flash_sale, std_unit_price_vnd,
        lag(snapshot_date)  over w as prev_snapshot_date,
        lag(price_vnd)      over w as prev_price_vnd,
        lag(is_discounted)  over w as prev_is_discounted,
        lag(discount_pct)   over w as prev_discount_pct
    from {{ ref('int_product_pack_parsed') }}
    window w as (partition by product_key order by snapshot_date)
)

select
    *,
    snapshot_date - prev_snapshot_date                                        as days_since_prev,
    price_vnd - prev_price_vnd                                                as price_change_vnd,
    round(100.0 * (price_vnd - prev_price_vnd) / nullif(prev_price_vnd, 0), 1) as price_change_pct,
    case
        when prev_snapshot_date is null      then 'moi_xuat_hien'
        when price_vnd > prev_price_vnd      then 'tang_gia'
        when price_vnd < prev_price_vnd      then 'giam_gia'
        else 'khong_doi'
    end                                                                       as price_change_type,
    case
        when prev_snapshot_date is null                       then null
        when is_discounted and not prev_is_discounted         then 'bat_dau_khuyen_mai'
        when not is_discounted and prev_is_discounted         then 'het_khuyen_mai'
        when is_discounted and discount_pct > prev_discount_pct then 'giam_sau_hon'
        when is_discounted and discount_pct < prev_discount_pct then 'giam_it_hon'
        else 'khong_doi'
    end                                                                       as promo_change_type
from ordered

-- Mỗi sản phẩm một dòng mỗi ngày. Lotte có sản phẩm nằm ở 2 nhóm cha (vd. vừa "Sữa" vừa "Chế phẩm từ sữa"):
-- giữ một dòng (danh mục xếp đầu theo mã) và ghi lại đủ danh sách danh mục / nhóm.
with ranked as (
    select
        *,
        row_number() over (partition by snapshot_date, product_key order by category_code) as rn,
        count(*)      over (partition by snapshot_date, product_key)                         as category_count,
        string_agg(category_code, ', ')  over (partition by snapshot_date, product_key)      as all_category_codes,
        string_agg(category_group, ', ') over (partition by snapshot_date, product_key)      as all_category_groups
    from {{ ref('int_products_unioned') }}
)

select
    snapshot_date, site, product_key, product_id, product_name, product_url,
    category_code, category_group,
    category_count,
    all_category_codes,
    all_category_groups,
    price_vnd, list_price_vnd, discount_vnd, discount_pct, is_discounted,
    pack_text, web_unit_price_vnd, web_unit_price_per,
    is_flash_sale, purchase_limit, remaining_slots,
    barcode, rating, rating_count, view_count, store_code,
    loaded_at
from ranked
where rn = 1

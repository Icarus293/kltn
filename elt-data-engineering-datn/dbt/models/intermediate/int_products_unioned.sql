-- Gộp sản phẩm của 2 siêu thị về cùng một cấu trúc cột (Lotteria là menu F&B, đi nhánh riêng ở marts).
-- Cột chỉ một web có thì web kia để null.
with bhx as (
    select
        snapshot_date, site, product_key, product_id, product_name, product_url,
        category_code, category_group,
        price_vnd, list_price_vnd, discount_vnd, discount_pct, is_discounted,
        pack_text,
        web_unit_price_vnd,
        web_unit_price_per,
        is_flash_sale,
        purchase_limit,
        remaining_slots,
        null::text      as barcode,
        null::numeric   as rating,
        null::integer   as rating_count,
        null::integer   as view_count,
        null::text      as store_code,
        loaded_at
    from {{ ref('stg_bhx__products') }}
),

lotte as (
    select
        snapshot_date, site, product_key, product_id, product_name, product_url,
        category_code, category_group,
        price_vnd, list_price_vnd, discount_vnd, discount_pct, is_discounted,
        null::text      as pack_text,          -- quy cách nằm trong tên, tách ở int_product_pack_parsed
        null::bigint    as web_unit_price_vnd,
        null::text      as web_unit_price_per,
        false           as is_flash_sale,
        null::integer   as purchase_limit,
        null::integer   as remaining_slots,
        barcode,
        rating,
        rating_count,
        view_count,
        store_code,
        loaded_at
    from {{ ref('stg_lotte__products') }}
)

select * from bhx
union all
select * from lotte

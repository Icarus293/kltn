-- Gộp sản phẩm của các siêu thị về cùng một cấu trúc cột (chuỗi F&B là menu, đi nhánh riêng ở marts).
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
),

coop as (
    select
        snapshot_date, site, product_key, product_id, product_name, product_url,
        category_code, category_group,
        price_vnd, list_price_vnd, discount_vnd, discount_pct, is_discounted,
        pack_text,                             -- chỉ có khi bán theo cân ("1 kg"); còn lại tách từ tên
        null::bigint    as web_unit_price_vnd,
        null::text      as web_unit_price_per,
        false           as is_flash_sale,
        null::integer   as purchase_limit,
        null::integer   as remaining_slots,
        null::text      as barcode,
        null::numeric   as rating,
        null::integer   as rating_count,
        null::integer   as view_count,
        null::text      as store_code,
        loaded_at
    from {{ ref('stg_coop__products') }}
),

kfm as (
    select
        snapshot_date, site, product_key, product_id, product_name, product_url,
        category_code, category_group,
        price_vnd, list_price_vnd, discount_vnd, discount_pct, is_discounted,
        null::text      as pack_text,
        null::bigint    as web_unit_price_vnd,
        null::text      as web_unit_price_per,
        false           as is_flash_sale,
        null::integer   as purchase_limit,
        promo_quota - promo_sold as remaining_slots,   -- suất khuyến mãi còn lại (nếu có)
        null::text      as barcode,
        null::numeric   as rating,
        null::integer   as rating_count,
        null::integer   as view_count,
        null::text      as store_code,
        loaded_at
    from {{ ref('stg_kfm__products') }}
),

go as (
    select
        snapshot_date, site, product_key, product_id, product_name, product_url,
        category_code, category_group,
        price_vnd, list_price_vnd, discount_vnd, discount_pct, is_discounted,
        null::text      as pack_text,
        null::bigint    as web_unit_price_vnd,
        null::text      as web_unit_price_per,
        false           as is_flash_sale,
        null::integer   as purchase_limit,
        null::integer   as remaining_slots,
        null::text      as barcode,
        null::numeric   as rating,
        null::integer   as rating_count,
        null::integer   as view_count,
        store_code,
        loaded_at
    from {{ ref('stg_go__products') }}
)

select * from bhx
union all
select * from lotte
union all
select * from coop
union all
select * from kfm
union all
select * from go

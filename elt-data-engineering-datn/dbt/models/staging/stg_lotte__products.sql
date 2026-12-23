-- Lotte Mart: làm sạch, đổi tên cột, lấy mã vạch, đánh giá, lượt xem. Quy cách nằm trong tên
-- sản phẩm ("Chai 500ML", "Thùng 30 Gói ... 88G") -> tách ở tầng intermediate.
-- Một sản phẩm có thể nằm ở 2 nhóm cha -> giữ nguyên ở đây, loại trùng ở tầng intermediate.
with source as (
    select * from {{ source('raw', 'fnb_product_snapshot') }}
    where site = 'lottemart'
),

renamed as (
    select
        snapshot_date,
        site,
        category                                        as category_code,
        category_group,
        product_id,
        site || ':' || product_id                       as product_key,
        trim(product_name)                              as product_name,
        product_url,
        nullif(payload ->> 'barcode', '')               as barcode,

        price                                           as price_vnd,
        coalesce(list_price, price)                     as list_price_vnd,
        coalesce(list_price, price) - price             as discount_vnd,
        case when coalesce(list_price, price) > price      -- không giảm giá -> 0 (thống nhất giữa các web)
             then coalesce(discount_pct, round(100.0 * (list_price - price) / list_price, 1))
             else 0 end                                 as discount_pct,
        coalesce(list_price, price) > price             as is_discounted,

        rating,
        rating_count,
        view_count,
        store                                           as store_code,
        -- nhãn "Tạm hết hàng" trên thẻ sản phẩm; parser chỉ giữ nhãn này trong card_text từ 16/12/2026 -> trước đó null
        case when snapshot_date >= date '2026-12-16'
             then (payload ->> 'card_text') ~ '(^|\| )(Tạm h|H)ết hàng( \||$)' end
                                                        as is_out_of_stock,

        _loaded_at                                      as loaded_at,
        _run_id                                         as run_id
    from source
)

select * from renamed

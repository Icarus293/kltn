-- Siêu thị GO!: làm sạch, đổi tên cột. Giá áp theo siêu thị đã chọn (cột store_code: "GO! An Lạc").
-- Quy cách nằm trong tên ("Thịt heo xay GO! VietGAP 500g"); mã hàng nội bộ GO! (item_code) ở payload.
with source as (
    select * from {{ source('raw', 'fnb_product_snapshot') }}
    where site = 'sieuthigo'
),

renamed as (
    select
        snapshot_date,
        site,
        category                                        as category_code,
        category_group,
        product_id,
        -- Mã hàng GO! (item_code) KHÔNG duy nhất: cùng mã "02595" vừa là bia Hoegaarden, vừa là cá ngừ, vừa là
        -- snack (353 mã bị dùng chung, phát hiện 08/12/2026 nhờ bản tin giá báo "giảm 96%" giả).
        -- Khóa = mã hàng + 8 ký tự md5 của tên đã chuẩn hóa: sản phẩm khác tên được tách riêng.
        site || ':' || product_id || ':' || left(md5(lower(regexp_replace(trim(product_name), '\s+', ' ', 'g'))), 8)
                                                        as product_key,
        trim(product_name)                              as product_name,
        product_url,
        payload ->> 'item_code'                         as item_code,
        store                                           as store_code,

        price                                           as price_vnd,
        coalesce(list_price, price)                     as list_price_vnd,
        coalesce(list_price, price) - price             as discount_vnd,
        case when coalesce(list_price, price) > price
             then coalesce(discount_pct, round(100.0 * (list_price - price) / list_price, 1))
             else 0 end                                 as discount_pct,
        coalesce(list_price, price) > price             as is_discounted,

        _loaded_at                                      as loaded_at,
        _run_id                                         as run_id
    from source
)

select * from renamed

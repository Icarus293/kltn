-- Bách Hóa Xanh: làm sạch, đổi tên cột, tách đơn giá web ghi sẵn và thông tin flash sale.
with source as (
    select * from {{ source('raw', 'fnb_product_snapshot') }}
    where site = 'bachhoaxanh'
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

        price                                           as price_vnd,
        coalesce(list_price, price)                     as list_price_vnd,
        coalesce(list_price, price) - price             as discount_vnd,
        case when coalesce(list_price, price) > price      -- không giảm giá -> 0 (thống nhất giữa các web)
             then coalesce(discount_pct, round(100.0 * (list_price - price) / list_price, 1))
             else 0 end                                 as discount_pct,
        coalesce(list_price, price) > price             as is_discounted,

        -- quy cách web ghi cạnh giá: "/Gói 200g" -> "Gói 200g"
        nullif(trim(leading '/' from trim(unit_text)), '')             as pack_text,
        -- đơn giá web ghi sẵn: "49.000đ/kg" -> 49000 và "kg"
        nullif(regexp_replace(substring(unit_price_text from '^[0-9.,]+'), '[.,]', '', 'g'), '')::bigint
                                                        as web_unit_price_vnd,
        substring(unit_price_text from '/\s*(\w+)\s*$') as web_unit_price_per,

        -- flash sale: "Tối đa 10 sp/đơn | Còn 50 suất | Kết thúc sau hh:mm:ss"
        promo_text,
        promo_text is not null                          as is_flash_sale,
        (regexp_match(promo_text, 'Tối đa (\d+)'))[1]::int  as purchase_limit,
        (regexp_match(promo_text, 'Còn (\d+)'))[1]::int     as remaining_slots,

        _loaded_at                                      as loaded_at,
        _run_id                                         as run_id
    from source
)

select * from renamed

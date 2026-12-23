-- Co.op Online (Co.opmart): làm sạch, đổi tên cột. Quy cách nằm trong tên ("Chân gà vỉ 500g – CP");
-- đơn vị bán (unit_text: "Vỉ", "Gói", "Kg"...) – sản phẩm bán theo "Kg" thì giá chính là đ/kg.
with source as (
    select * from {{ source('raw', 'fnb_product_snapshot') }}
    where site = 'cooponline'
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
        nullif(trim(group_name), '')                    as brand,
        nullif(trim(unit_text), '')                     as sale_unit,
        -- bán theo cân: giá niêm yết là giá 1 kg / 100 g -> làm quy cách cho bước tách đơn giá
        case lower(trim(unit_text)) when 'kg' then '1 kg' when '100g' then '100 g' end
                                                        as pack_text,

        price                                           as price_vnd,
        coalesce(list_price, price)                     as list_price_vnd,
        coalesce(list_price, price) - price             as discount_vnd,
        case when coalesce(list_price, price) > price      -- không giảm giá -> 0 (thống nhất giữa các web)
             then coalesce(discount_pct, round(100.0 * (list_price - price) / list_price, 1))
             else 0 end                                 as discount_pct,
        coalesce(list_price, price) > price             as is_discounted,
        (payload ->> 'out_of_stock')::boolean           as is_out_of_stock,   -- nhãn "Tạm hết hàng" (cửa hàng đã chọn)

        _loaded_at                                      as loaded_at,
        _run_id                                         as run_id
    from source
)

select * from renamed

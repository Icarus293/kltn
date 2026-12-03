-- Lotteria (chuỗi thức ăn nhanh): mỗi dòng là một món trong menu, theo ngày.
-- Một món có thể nằm ở nhiều nhóm (BEST SELLER, PROMOTION...): menu_group là nhóm đầu tiên,
-- menu_groups giữ đủ danh sách.
with source as (
    select * from {{ source('raw', 'fnb_product_snapshot') }}
    where site = 'lotteria'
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

        group_name                                      as menu_group,
        array_to_string(array(select jsonb_array_elements_text(payload -> 'groups')), ', ')
                                                        as menu_groups,
        nullif(trim(unit_text), '')                     as serving_text,          -- "2 NGƯỜI"
        (regexp_match(unit_text, '(\d+)\s*NGƯỜI'))[1]::int as serves_people,
        -- combo: tên có combo/set/tên gói, hoặc món thuộc nhóm COMBO / SET / PACK / PROMOTION
        product_name ~* 'combo|set|yeu thuong|ron rang|tien loi'
            or (payload -> 'groups')::text ~* 'combo|set|pack|promotion' as is_combo,

        price                                           as price_vnd,
        coalesce(list_price, price)                     as list_price_vnd,
        coalesce(list_price, price) - price             as discount_vnd,
        case when coalesce(list_price, price) > price      -- không giảm giá -> 0 (thống nhất giữa các web)
             then coalesce(discount_pct, round(100.0 * (list_price - price) / list_price, 1))
             else 0 end                                 as discount_pct,
        coalesce(list_price, price) > price             as is_discounted,

        _loaded_at                                      as loaded_at,
        _run_id                                         as run_id
    from source
)

select * from renamed

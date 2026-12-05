-- The Coffee House: mỗi dòng là một món trong menu, theo ngày (cùng cấu trúc cột với stg_lotteria__menu).
-- menu_group = nhóm chính (bỏ nhóm quảng bá "Món Mới Phải Thử"); menu_groups giữ đủ danh sách.
with source as (
    select * from {{ source('raw', 'fnb_product_snapshot') }}
    where site = 'thecoffeehouse'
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
        null::text                                      as serving_text,
        null::int                                       as serves_people,
        product_name ~* 'combo'                         as is_combo,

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

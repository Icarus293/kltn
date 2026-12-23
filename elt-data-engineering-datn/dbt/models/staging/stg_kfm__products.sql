-- Kingfoodmart: làm sạch, đổi tên cột, xếp lại nhóm chuẩn theo DANH MỤC CON trong URL sản phẩm.
-- Kingfoodmart chỉ có 13 danh mục lớn gộp nhiều loại (vd. "Thịt, cá, trứng, thủy hải sản") -> nhóm khai báo
-- trong categories.yaml chỉ là mặc định; danh mục con (group_name: "tom-muc-cua", "trung-ga"...) chính xác hơn.
-- "Đã bán 527/1.000" là số SUẤT khuyến mãi đã bán / tổng suất, không phải tổng số đã bán.
with source as (
    select * from {{ source('raw', 'fnb_product_snapshot') }}
    where site = 'kingfoodmart'
),

renamed as (
    select
        snapshot_date,
        site,
        category                                        as category_code,
        nullif(trim(group_name), '')                    as sub_category,
        category_group                                  as default_group,
        product_id,
        site || ':' || product_id                       as product_key,
        trim(product_name)                              as product_name,
        product_url,

        price                                           as price_vnd,
        coalesce(list_price, price)                     as list_price_vnd,
        coalesce(list_price, price) - price             as discount_vnd,
        case when coalesce(list_price, price) > price
             then coalesce(discount_pct, round(100.0 * (list_price - price) / list_price, 1))
             else 0 end                                 as discount_pct,
        coalesce(list_price, price) > price             as is_discounted,

        promo_text,
        coalesce(promo_text like '%Đặt trước%', false)  as is_preorder,
        -- nhãn "Hết hàng" trên thẻ sản phẩm (một ô riêng trong card_text, không lẫn với tên)
        (payload ->> 'card_text') ~ '(^|\| )(Tạm h|H)ết hàng( \||$)'
                                                        as is_out_of_stock,
        (payload ->> 'promo_sold')::int                 as promo_sold,
        (payload ->> 'promo_quota')::int                as promo_quota,

        _loaded_at                                      as loaded_at,
        _run_id                                         as run_id
    from source
)

select
    *,
    -- nhóm chuẩn theo danh mục con (ưu tiên từ trên xuống), không khớp thì dùng nhóm mặc định
    case
        when sub_category ~ '(^|-)kem($|-)'                                           then 'dong_lanh'
        when sub_category ~ '(cha-ca|ca-vien|bo-vien|xuc-xich|salami|lap-xuong|dong-lanh)'
             and default_group in ('thit', 'dong_lanh')                               then 'dong_lanh'
        when sub_category ~ '(^ca-|-ca-|^tom|tom-|muc|cua|ngheu|so-|oc-|hau|hai-san|luon|ech)'
             and default_group in ('thit', 'dong_lanh')                               then 'thuy_san'
        when sub_category ~ '^trung'                                                  then 'trung'
        when sub_category ~ '(pho-mai|vang-sua|^bo-|-bo-|sua-chua|kem-tuoi|whipping)'
             and default_group in ('sua', 'che_pham_sua')                             then 'che_pham_sua'
        when sub_category ~ '(^tra|-tra-|ca-phe|cacao)'                               then 'tra_ca_phe'
        when sub_category ~ '(ngu-coc|yen-mach|granola)'                              then 'do_kho'
        when sub_category ~ '(do-hop|pate|ca-hop|thit-hop|xuc-xich)'
             and default_group = 'gao_mi'                                             then 'do_kho'
        when sub_category ~ '(^rau|-rau-|^cu-|xa-lach|^nam|bap-cai|bong-cai|bau-bi)'  then 'rau_cu'
        when sub_category ~ '^gao'                                                    then 'gao_mi'
        else default_group
    end                                                 as category_group
from renamed

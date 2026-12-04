-- Sản phẩm siêu thị (Bách Hóa Xanh, Lotte Mart): một dòng mỗi sản phẩm, thuộc tính lấy theo lần thu thập
-- MỚI NHẤT; kèm ngày xuất hiện đầu/cuối để biết sản phẩm còn bán hay đã biến mất khỏi web.
-- Menu Lotteria nằm ở mart_fnb_menu (cấu trúc khác: món ăn, combo, khẩu phần).
with history as (
    select
        *,
        row_number() over (partition by product_key order by snapshot_date desc) as rn,
        min(snapshot_date) over (partition by product_key)                       as first_seen_date,
        max(snapshot_date) over (partition by product_key)                       as last_seen_date,
        count(*)           over (partition by product_key)                       as days_seen
    from {{ ref('int_product_pack_parsed') }}
),

site_latest as (
    select site, max(snapshot_date) as site_last_date
    from {{ ref('int_product_pack_parsed') }}
    group by site
)

select
    h.product_key,
    h.site,
    h.product_id,
    h.product_name,
    h.product_url,
    h.category_group,
    h.category_code,
    h.all_category_codes,
    h.barcode,
    h.pack_text,
    h.measure_type,
    h.unit_size,
    h.unit_size_uom,
    h.pack_count,
    h.total_grams,
    h.total_ml,
    h.total_pieces,
    h.std_unit,
    h.first_seen_date,
    h.last_seen_date,
    h.days_seen,
    h.last_seen_date = s.site_last_date      as is_active      -- còn xuất hiện ở lần thu thập mới nhất của web
from history h
join site_latest s on s.site = h.site
where h.rn = 1

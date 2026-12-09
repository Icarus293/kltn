-- Cặp ứng viên ghép CÙNG MỘT sản phẩm giữa hai siêu thị (bước 1–4 của quy trình ghép nối bản ghi).
-- Grain: một dòng mỗi cặp (sản phẩm siêu thị A, sản phẩm siêu thị B) là cặp "chọn nhau tốt nhất" và có độ tương
-- đồng tên từ 0,3. Bảng dùng để ĐÁNH GIÁ và chọn ngưỡng (seed product_match_labels); mart_product_match lọc theo
-- ngưỡng rồi gom nhóm.
--   1. Chuẩn hóa tên: chữ thường, bỏ quy cách (500g, 1 lít), từ bao bì + số lượng (lốc 4, thùng 24), ký tự thừa.
--   2. Chia khối: khác siêu thị, cùng nhóm hàng, cùng loại đo, cùng số lượng trong gói, cỡ mỗi đơn vị lệch <= 5%.
--   3. So khớp: độ tương đồng trigram (pg_trgm.similarity) giữa hai tên đã chuẩn hóa.
--   4. Mutual best: B là ứng viên tốt nhất của A trong siêu thị của B, và ngược lại.
{{ config(pre_hook="create extension if not exists pg_trgm") }}

with products as (
    select
        p.product_key, p.site, p.product_name, p.category_group, p.measure_type,
        coalesce(p.pack_count, 1)                                                     as pack_count,
        case p.unit_size_uom when 'kg' then p.unit_size * 1000 when 'l' then p.unit_size * 1000
             else p.unit_size end                                                    as unit_qty,   -- g hoặc ml
        trim(regexp_replace(regexp_replace(regexp_replace(regexp_replace(lower(p.product_name),
            '\d+([.,]\d+)?\s*(kg|gr|gram|g|ml|lít|lit|l)\M', ' ', 'g'),
            '\m(lốc|lô|thùng|hộp|gói|chai|lon|bịch|túi|combo|hũ|hủ|khay|vỉ|set|bộ|x)\M\s*\d*', ' ', 'g'),
            '[^[:alnum:][:space:]]', ' ', 'g'),
            '\s+', ' ', 'g'))                                                         as core_name
    from {{ ref('dim_product') }} p
    join {{ ref('dim_site') }} s on s.site = p.site
    where p.is_active and s.site_type = 'Siêu thị'
      and p.measure_type in ('weight', 'volume') and p.unit_size > 0
),

candidates as (
    select
        a.product_key as key_a, b.product_key as key_b, a.site as site_a, b.site as site_b,
        a.product_name as name_a, b.product_name as name_b, a.core_name as core_a, b.core_name as core_b,
        a.category_group, a.measure_type, a.pack_count, a.unit_qty as unit_qty_a, b.unit_qty as unit_qty_b,
        similarity(a.core_name, b.core_name) as sim
    from products a
    join products b
      on a.site < b.site
     and a.category_group = b.category_group
     and a.measure_type = b.measure_type
     and a.pack_count = b.pack_count
     and abs(a.unit_qty - b.unit_qty) <= 0.05 * greatest(a.unit_qty, b.unit_qty)
),

ranked as (
    select *,
        row_number() over (partition by key_a, site_b order by sim desc, key_b) as rank_a,
        row_number() over (partition by key_b, site_a order by sim desc, key_a) as rank_b
    from candidates
)

select
    key_a, key_b, site_a, site_b, name_a, name_b, core_a, core_b,
    category_group, measure_type, pack_count, unit_qty_a, unit_qty_b,
    round(sim::numeric, 3) as similarity
from ranked
where rank_a = 1 and rank_b = 1 and sim >= 0.3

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

-- Tối ưu 16/12/2026 (model này chiếm 4–13 phút / lượt dbt từ 09/12). EXPLAIN ANALYZE cho thấy: ghép theo
-- khối (nhóm hàng + loại đo + số gói) ra 86 triệu cặp thô, và Postgres tính similarity() TRƯỚC điều kiện rẻ "cỡ lệch
-- <= 5%" trong cùng bộ lọc -> tính độ tương đồng 86 triệu lần thay vì 1,9 triệu. Sửa:
--   1. blocked (MATERIALIZED): lọc khối + cỡ xong mới chốt -> similarity chỉ tính trên ~1,9 triệu cặp;
--   2. lọc ngưỡng 0,3 TRƯỚC khi xếp hạng (còn ~88 nghìn cặp), chỉ xếp hạng trên khóa + điểm, tên ghép vào sau.
-- Kết quả không đổi (đã so từng dòng với bản cũ): cặp hạng 1 có sim >= 0,3 thì mọi cặp có thể vượt / hòa nó cũng có
-- sim >= 0,3 nên vẫn nằm trong tập đã lọc.
blocked as materialized (
    select
        a.product_key as key_a, b.product_key as key_b, a.site as site_a, b.site as site_b,
        a.core_name as core_a, b.core_name as core_b
    from products a
    join products b
      on a.site < b.site
     and a.category_group = b.category_group
     and a.measure_type = b.measure_type
     and a.pack_count = b.pack_count
     and abs(a.unit_qty - b.unit_qty) <= 0.05 * greatest(a.unit_qty, b.unit_qty)
),

candidates as (
    select key_a, key_b, site_a, site_b, similarity(core_a, core_b) as sim
    from blocked
),

ranked as (
    select *,
        row_number() over (partition by key_a, site_b order by sim desc, key_b) as rank_a,
        row_number() over (partition by key_b, site_a order by sim desc, key_a) as rank_b
    from candidates
    where sim >= 0.3
)

select
    r.key_a, r.key_b, r.site_a, r.site_b, a.product_name as name_a, b.product_name as name_b,
    a.core_name as core_a, b.core_name as core_b,
    a.category_group, a.measure_type, a.pack_count, a.unit_qty as unit_qty_a, b.unit_qty as unit_qty_b,
    round(r.sim::numeric, 3) as similarity
from ranked r
join products a on a.product_key = r.key_a
join products b on b.product_key = r.key_b
where r.rank_a = 1 and r.rank_b = 1

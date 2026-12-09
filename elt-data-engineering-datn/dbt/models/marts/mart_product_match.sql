-- Nhóm CÙNG MỘT sản phẩm ở nhiều siêu thị, kèm giá lần thu thập mới nhất -> so giá 1:1 (chỉ số giá cùng sản phẩm).
-- Grain: một dòng mỗi sản phẩm thuộc một nhóm ghép được (từ 2 siêu thị trở lên).
-- Bước 5 của quy trình ghép nối: lấy các cặp ở mart_product_pairs có độ tương đồng >= ngưỡng
-- (var match_min_similarity – chọn theo mẫu gán nhãn tay, xem seed product_match_labels), rồi gom các cặp nối nhau
-- thành nhóm (thành phần liên thông); group_id = product_key nhỏ nhất trong nhóm.
{% set min_sim = var('match_min_similarity', 0.7) %}

with recursive pairs as (
    select key_a, key_b, similarity from {{ ref('mart_product_pairs') }}
    where similarity >= {{ min_sim }}
),

edges as (
    select key_a as src, key_b as dst from pairs
    union all
    select key_b, key_a from pairs
),

reach (product_key, root) as (   -- UNION (không ALL) loại dòng trùng nên đệ quy dừng kể cả khi đồ thị có chu trình
    select src, src from edges
    union
    select e.dst, r.root from reach r join edges e on e.src = r.product_key
),

groups as (
    select product_key, min(root) as group_id from reach group by product_key
),

best_sim as (
    select k, max(similarity) as best_similarity from (
        select key_a as k, similarity from pairs union all select key_b, similarity from pairs) x
    group by k
),

latest as (
    select f.*
    from {{ ref('fct_price_daily') }} f
    join (select site, max(snapshot_date) as d from {{ ref('fct_price_daily') }} group by site) l
      on l.site = f.site and l.d = f.snapshot_date
),

grouped as (
    select
        g.group_id, p.product_key, p.site, s.site_name, p.product_name, p.category_group, p.measure_type,
        coalesce(p.pack_count, 1) as pack_count, p.total_grams, p.total_ml, bs.best_similarity,
        f.snapshot_date, f.price_vnd, f.list_price_vnd, f.discount_pct, f.is_discounted, f.std_unit,
        f.std_unit_price_vnd
    from groups g
    join {{ ref('dim_product') }} p using (product_key)
    join {{ ref('dim_site') }} s on s.site = p.site
    join best_sim bs on bs.k = g.product_key
    left join latest f using (product_key)
),

-- Kiểm tra hợp lý theo giá: cùng một món hàng không thể đắt gấp > 2,5 lần nơi khác. Chênh như vậy gần như luôn do
-- quy cách bị đọc thiếu ("Mirinda lon 320ml" ở một siêu thị thực ra là lốc 6 lon) -> loại khỏi nhóm.
group_median as (
    select group_id, percentile_cont(0.5) within group (order by price_vnd) as median_price
    from grouped where price_vnd > 0 group by group_id
),

checked as (
    select g.*
    from grouped g
    join group_median m using (group_id)
    where g.price_vnd between m.median_price / {{ var('match_max_price_ratio', 2.5) }}
                          and m.median_price * {{ var('match_max_price_ratio', 2.5) }}
),

group_size as (
    select group_id, count(distinct site) as n_sites from checked group by group_id
)

select gs.n_sites, c.*
from checked c
join group_size gs using (group_id)
where gs.n_sites >= 2

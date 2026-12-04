-- Nhóm danh mục chuẩn dùng chung giữa các website (danh mục gốc của từng web đã được gán nhóm lúc crawl).
select
    category_group,
    ten_nhom        as category_name,
    nganh           as sector,
    thu_tu          as sort_order
from {{ ref('seed_category_groups') }}

-- Danh mục website nguồn (2 siêu thị + 1 chuỗi F&B).
select
    site,
    ten_hien_thi    as site_name,
    loai_hinh       as site_type,
    website,
    khu_vuc_gia     as price_area
from {{ ref('seed_sites') }}

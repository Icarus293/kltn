-- Ảnh sản phẩm / món (một dòng mỗi product_key): link ảnh công khai MỚI NHẤT mà parser đọc được trong thẻ sản
-- phẩm (payload ->> 'image'; thêm từ 17/12/2026, các ngày trước bổ sung bằng scripts/backfill_images.py từ HTML gốc).
-- Dashboard chỉ hiển thị ảnh trực tiếp từ máy chủ của website, hệ thống không tải / lưu ảnh.
-- Khóa sản phẩm phải khớp tầng staging (GO!: mã hàng + md5 tên, xem stg_go__products).
with images as (
    select
        case when site = 'sieuthigo'
             then site || ':' || product_id || ':'
                  || left(md5(lower(regexp_replace(trim(product_name), '\s+', ' ', 'g'))), 8)
             else site || ':' || product_id end    as product_key,
        site,
        payload ->> 'image'                         as image_url,
        snapshot_date
    from {{ source('raw', 'fnb_product_snapshot') }}
    where payload ->> 'image' like 'http%'
)

select distinct on (product_key)
    product_key,
    site,
    image_url,
    snapshot_date                                   as image_seen_date
from images
order by product_key, snapshot_date desc

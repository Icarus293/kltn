-- Kiểm tra chéo phần tách quy cách với đơn giá đ/kg Bách Hóa Xanh ghi sẵn trên web.
-- Web tính đơn giá lúc theo giá gốc (vd. rau củ), lúc theo giá flash sale (vd. thịt) -> coi là khớp
-- khi đơn giá hệ thống tự tính (theo giá bán HOẶC giá gốc) lệch không quá 5%.
-- Trả về các dòng không khớp (đạt khi 0 dòng). Mức warn: rau củ bán theo "khoảng" khối lượng
-- (vd. "Dưa leo 1-2 trái, 200g") có thể lệch thật.
{{ config(severity='warn') }}

select
    snapshot_date, product_key, product_name, pack_source, price_vnd, list_price_vnd,
    web_unit_price_vnd, std_unit_price_vnd, std_unit_list_price_vnd
from {{ ref('int_product_pack_parsed') }}
where site = 'bachhoaxanh'
  and web_unit_price_per = 'kg'
  and web_unit_price_vnd > 0
  and measure_type = 'weight'
  and abs(std_unit_price_vnd      - web_unit_price_vnd) > 0.05 * web_unit_price_vnd
  and abs(std_unit_list_price_vnd - web_unit_price_vnd) > 0.05 * web_unit_price_vnd

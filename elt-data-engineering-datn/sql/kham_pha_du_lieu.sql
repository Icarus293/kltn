-- =====================================================================================================
--  KHÁM PHÁ DỮ LIỆU – database `warehouse` (PostgreSQL, cổng 5433). Mở file này bằng DBeaver.
--  Chạy từng câu: đặt con trỏ vào câu rồi Ctrl+Enter. Không câu nào sửa dữ liệu (chỉ SELECT).
--  Quy ước: "mới nhất" = lần thu thập mới nhất CỦA TỪNG WEBSITE (các web có thể khác ngày).
--
--  0. Tổng quan kho          1. Tầng raw            2. Nhật ký thu thập (chất lượng nguồn)
--  3. Tầng staging           4. Tầng intermediate   5. Tầng marts (phân tích)
--  6. Kiểm tra chất lượng dữ liệu
-- =====================================================================================================


-- =====================================================================================================
-- 0. TỔNG QUAN KHO
-- =====================================================================================================

-- 0.1 Mọi bảng / view theo tầng: số dòng (ước tính nhanh từ thống kê PostgreSQL) và số cột
select t.table_schema                                   as tang,
       t.table_name                                     as bang,
       case t.table_type when 'VIEW' then 'view' else 'bảng' end as loai,
       coalesce(s.n_live_tup, 0)                        as so_dong_uoc_tinh,
       (select count(*) from information_schema.columns c
        where c.table_schema = t.table_schema and c.table_name = t.table_name) as so_cot
from information_schema.tables t
left join pg_stat_user_tables s on s.schemaname = t.table_schema and s.relname = t.table_name
where t.table_schema in ('raw', 'seeds', 'staging', 'intermediate', 'marts')
order by array_position(array['raw', 'seeds', 'staging', 'intermediate', 'marts'], t.table_schema::text), 2;

-- 0.2 Có bao nhiêu ngày dữ liệu, mỗi website có từ ngày nào đến ngày nào
select site                                             as website,
       min(snapshot_date)                               as tu_ngay,
       max(snapshot_date)                               as den_ngay,
       count(distinct snapshot_date)                    as so_ngay,
       count(*)                                         as tong_dong
from raw.fnb_product_snapshot
group by 1 order by 1;


-- =====================================================================================================
-- 1. TẦNG RAW – dữ liệu nguyên trạng do Airflow nạp
-- =====================================================================================================

-- 1.1 Cấu trúc bảng raw: tên cột, kiểu
select ordinal_position as stt, column_name as ten_cot, data_type as kieu
from information_schema.columns
where table_schema = 'raw' and table_name = 'fnb_product_snapshot'
order by ordinal_position;

-- 1.2 Ma trận ngày × website (số dòng) – thấy ngay ngày nào web nào thiếu
select snapshot_date                                                    as ngay,
       count(*) filter (where site = 'bachhoaxanh')                     as bhx,
       count(*) filter (where site = 'lottemart')                       as lotte,
       count(*) filter (where site = 'cooponline')                      as coop,
       count(*) filter (where site = 'kingfoodmart')                    as kingfood,
       count(*) filter (where site = 'sieuthigo')                       as go,
       count(*) filter (where site = 'lotteria')                        as lotteria,
       count(*) filter (where site = 'dominos')                         as dominos,
       count(*) filter (where site = 'thecoffeehouse')                  as tch,
       count(*)                                                         as tong
from raw.fnb_product_snapshot
group by 1 order by 1 desc;

-- 1.3 Ảnh chụp mới nhất của từng website: số danh mục, sản phẩm, % đang giảm giá, khoảng giá
with latest as (
    select *, max(snapshot_date) over (partition by site) as d_max
    from raw.fnb_product_snapshot
)
select site                                                             as website,
       d_max                                                            as ngay,
       count(distinct category)                                         as so_danh_muc,
       count(distinct product_id)                                       as so_san_pham,
       round(100.0 * count(*) filter (where list_price > price) / count(*), 1) as pct_dang_giam,
       min(price)                                                       as gia_thap_nhat,
       percentile_cont(0.5) within group (order by price)::bigint       as gia_trung_vi,
       max(price)                                                       as gia_cao_nhat
from latest
where snapshot_date = d_max
group by 1, 2 order by 4 desc;

-- 1.4 Độ đầy đủ của các cột theo website (% dòng có giá trị) – web nào có trường nào
select site                                                             as website,
       count(*)                                                         as so_dong,
       round(100.0 * count(product_name) / count(*), 0)                 as ten,
       round(100.0 * count(price) / count(*), 0)                        as gia,
       round(100.0 * count(list_price) / count(*), 0)                   as gia_goc,
       round(100.0 * count(unit_text) / count(*), 0)                    as quy_cach_don_vi,
       round(100.0 * count(unit_price_text) / count(*), 0)             as don_gia_web,
       round(100.0 * count(promo_text) / count(*), 0)                   as khuyen_mai,
       round(100.0 * count(rating) / count(*), 0)                       as danh_gia,
       round(100.0 * count(view_count) / count(*), 0)                   as luot_xem,
       round(100.0 * count(group_name) / count(*), 0)                   as nhom_hoac_thuong_hieu,
       round(100.0 * count(store) / count(*), 0)                        as cua_hang
from raw.fnb_product_snapshot
where snapshot_date = (select max(snapshot_date) from raw.fnb_product_snapshot)
group by 1 order by 2 desc;

-- 1.5 Xem mẫu dữ liệu gốc của một website (đổi tên web ở dòng where)
select category, product_id, product_name, price, list_price, discount_pct, unit_text, promo_text, group_name,
       store, payload
from raw.fnb_product_snapshot
where site = 'cooponline'
  and snapshot_date = (select max(snapshot_date) from raw.fnb_product_snapshot where site = 'cooponline')
order by category, price
limit 200;


-- =====================================================================================================
-- 2. NHẬT KÝ THU THẬP – chất lượng nguồn (độ phủ, thời gian cào, danh mục lỗi)
-- =====================================================================================================

-- 2.1 Tóm tắt mỗi ngày × website (lần thử CUỐI của mỗi danh mục)
with last_try as (
    select distinct on (snapshot_date, site, category) *
    from raw._ingestion_log
    order by snapshot_date, site, category, finished_at desc
)
select snapshot_date                                                    as ngay,
       site                                                             as website,
       count(*)                                                         as danh_muc,
       count(*) filter (where status = 'success')                       as thanh_cong,
       count(*) filter (where status <> 'success')                      as loi_hoac_bo_qua,
       sum(rows_loaded) filter (where status = 'success')               as dong_nap,
       round(avg(coverage_pct), 1)                                      as do_phu_tb,
       min(coverage_pct)                                                as do_phu_thap_nhat,
       round(sum(crawl_seconds) / 60, 1)                                as phut_cao
from last_try
group by 1, 2 order by 1 desc, 2;

-- 2.2 Danh mục độ phủ thấp (< 95%) – chỉ web công bố tổng số (Lotte, Co.op, Kingfoodmart)
select snapshot_date, site, category, items_seen, offer_count, rows_loaded, coverage_pct, crawl_seconds
from raw._ingestion_log
where status = 'success' and coverage_pct < 95
order by snapshot_date desc, coverage_pct;

-- 2.3 Danh mục bị bỏ qua / lỗi và lý do
select finished_at, site, category, status, left(error, 200) as ly_do
from raw._ingestion_log
where status <> 'success'
order by finished_at desc;

-- 2.4 Danh mục cào lâu nhất (tìm chỗ cần tối ưu)
select snapshot_date, site, category, items_seen, actions as so_lan_cuon_bam, crawl_seconds,
       round(crawl_seconds / nullif(items_seen, 0), 2) as giay_moi_san_pham
from raw._ingestion_log
where status = 'success'
order by crawl_seconds desc
limit 30;


-- =====================================================================================================
-- 3. TẦNG STAGING – mỗi nguồn một model, đã làm sạch / đổi tên
-- =====================================================================================================

-- 3.1 Số dòng mỗi model staging (ngày mới nhất của nguồn đó)
select 'stg_bhx__products' as model, max(snapshot_date) as ngay, count(*) filter (where snapshot_date = (select max(snapshot_date) from staging.stg_bhx__products)) as so_dong from staging.stg_bhx__products
union all select 'stg_lotte__products', max(snapshot_date), count(*) filter (where snapshot_date = (select max(snapshot_date) from staging.stg_lotte__products)) from staging.stg_lotte__products
union all select 'stg_coop__products',  max(snapshot_date), count(*) filter (where snapshot_date = (select max(snapshot_date) from staging.stg_coop__products))  from staging.stg_coop__products
union all select 'stg_kfm__products',   max(snapshot_date), count(*) filter (where snapshot_date = (select max(snapshot_date) from staging.stg_kfm__products))   from staging.stg_kfm__products
union all select 'stg_go__products',    max(snapshot_date), count(*) filter (where snapshot_date = (select max(snapshot_date) from staging.stg_go__products))    from staging.stg_go__products
union all select 'stg_lotteria__menu',  max(snapshot_date), count(*) filter (where snapshot_date = (select max(snapshot_date) from staging.stg_lotteria__menu))  from staging.stg_lotteria__menu
union all select 'stg_dominos__menu',   max(snapshot_date), count(*) filter (where snapshot_date = (select max(snapshot_date) from staging.stg_dominos__menu))   from staging.stg_dominos__menu
union all select 'stg_tch__menu',       max(snapshot_date), count(*) filter (where snapshot_date = (select max(snapshot_date) from staging.stg_tch__menu))       from staging.stg_tch__menu;

-- 3.2 Bách Hóa Xanh: flash sale đang chạy (giới hạn mua, số suất còn lại)
select product_name, price_vnd, list_price_vnd, discount_pct, purchase_limit, remaining_slots, promo_text
from staging.stg_bhx__products
where is_flash_sale and snapshot_date = (select max(snapshot_date) from staging.stg_bhx__products)
order by discount_pct desc;

-- 3.3 Lotte Mart: sản phẩm được xem nhiều nhất và đánh giá
select category_group, product_name, price_vnd, view_count, rating, rating_count, barcode
from staging.stg_lotte__products
where snapshot_date = (select max(snapshot_date) from staging.stg_lotte__products)
order by view_count desc nulls last
limit 30;

-- 3.4 Co.op Online: thương hiệu nhiều sản phẩm nhất và tỉ lệ đang giảm giá
select brand, count(*) as so_sp, round(100.0 * avg(is_discounted::int), 1) as pct_giam,
       percentile_cont(0.5) within group (order by price_vnd)::bigint as gia_trung_vi
from staging.stg_coop__products
where snapshot_date = (select max(snapshot_date) from staging.stg_coop__products)
group by 1 order by 2 desc
limit 30;

-- 3.5 Kingfoodmart: danh mục con -> nhóm chuẩn đã xếp lại (kiểm tra quy tắc xếp nhóm)
select default_group as nhom_mac_dinh, category_group as nhom_xep_lai, sub_category, count(*) as so_sp
from staging.stg_kfm__products
where snapshot_date = (select max(snapshot_date) from staging.stg_kfm__products)
group by 1, 2, 3 order by 1, 4 desc;

-- 3.6 Siêu thị GO!: cửa hàng áp giá và sản phẩm giảm sâu nhất
select store_code, category_group, product_name, price_vnd, list_price_vnd, discount_pct
from staging.stg_go__products
where snapshot_date = (select max(snapshot_date) from staging.stg_go__products)
order by discount_pct desc
limit 30;

-- 3.7 3 chuỗi F&B: số món, combo, giá thấp / trung vị / cao theo nhóm món
select m.site as chuoi, menu_group as nhom_mon, count(*) as so_mon,
       count(*) filter (where is_combo) as combo,
       min(price_vnd) as re_nhat,
       percentile_cont(0.5) within group (order by price_vnd)::bigint as trung_vi,
       max(price_vnd) as dat_nhat
from (select * from staging.stg_lotteria__menu union all select * from staging.stg_dominos__menu
      union all select * from staging.stg_tch__menu) m
join (select site, max(snapshot_date) as d from raw.fnb_product_snapshot group by site) l
  on l.site = m.site and l.d = m.snapshot_date
group by 1, 2 order by 1, 6 desc;


-- =====================================================================================================
-- 4. TẦNG INTERMEDIATE – gộp 5 siêu thị, loại trùng, tách quy cách -> đơn giá chuẩn, biến động giá
-- =====================================================================================================

-- 4.1 Tỉ lệ tách được quy cách theo website (ngày mới nhất của mỗi web)
select p.site as website,
       count(*) as so_sp,
       round(100.0 * count(measure_type) / count(*), 1) as pct_tach_duoc,
       count(*) filter (where measure_type = 'weight') as theo_kg,
       count(*) filter (where measure_type = 'volume') as theo_lit,
       count(*) filter (where measure_type = 'count')  as theo_don_vi
from intermediate.int_product_pack_parsed p
join (select site, max(snapshot_date) as d from intermediate.int_product_pack_parsed group by site) l
  on l.site = p.site and l.d = p.snapshot_date
group by 1 order by 3;

-- 4.2 Mẫu sản phẩm KHÔNG tách được quy cách (để cải thiện quy tắc)
select site, category_group, product_name, pack_text
from intermediate.int_product_pack_parsed
where measure_type is null
  and snapshot_date = (select max(snapshot_date) from intermediate.int_product_pack_parsed)
order by random()
limit 50;

-- 4.3 Kết quả tách quy cách: tổng khối lượng / thể tích / số đơn vị và đơn giá chuẩn
select site, category_group, product_name, pack_source, pack_count, total_grams, total_ml, total_pieces,
       price_vnd, std_unit_price_vnd, std_unit
from intermediate.int_product_pack_parsed
where snapshot_date = (select max(snapshot_date) from intermediate.int_product_pack_parsed)
order by category_group, std_unit_price_vnd;

-- 4.4 Đơn giá chuẩn bất thường (rất cao / rất thấp so với nhóm) – nghi tách quy cách sai
with cur as (
    select * from intermediate.int_product_pack_parsed
    where std_unit_price_vnd is not null
      and snapshot_date = (select max(snapshot_date) from intermediate.int_product_pack_parsed)
), med as (
    select category_group, std_unit,
           percentile_cont(0.5) within group (order by std_unit_price_vnd) as trung_vi_nhom
    from cur group by 1, 2
), p as (
    select cur.*, med.trung_vi_nhom from cur join med using (category_group, std_unit)
)
select site, category_group, std_unit, product_name, price_vnd, std_unit_price_vnd, trung_vi_nhom::bigint,
       round((std_unit_price_vnd / nullif(trung_vi_nhom, 0))::numeric, 1) as gap_bao_nhieu_lan
from p
where std_unit_price_vnd > 10 * trung_vi_nhom or std_unit_price_vnd < trung_vi_nhom / 10
order by gap_bao_nhieu_lan desc;

-- 4.5 Biến động giá: tăng / giảm nhiều nhất so với lần thu thập trước
select snapshot_date, site, product_name, prev_price_vnd, price_vnd, price_change_pct, promo_change_type
from intermediate.int_price_changes
where price_change_type in ('tang_gia', 'giam_gia')
order by abs(price_change_pct) desc
limit 50;

-- 4.6 Đếm loại biến động theo ngày × website
select snapshot_date, site, price_change_type, count(*)
from intermediate.int_price_changes
group by 1, 2, 3 order by 1 desc, 2, 3;


-- =====================================================================================================
-- 5. TẦNG MARTS – bảng phân tích (dashboard đọc bản sao DuckDB của các bảng này)
-- =====================================================================================================

-- 5.1 So sánh 5 siêu thị: đơn giá TRUNG VỊ đ/kg theo nhóm hàng (mỗi web lấy ngày mới nhất của nó)
with latest as (
    select c.* from marts.mart_category_compare c
    join (select site, max(snapshot_date) as d from marts.mart_category_compare group by site) l
      on l.site = c.site and l.d = c.snapshot_date
)
select category_name                                                           as nhom_hang,
       max(median_price_per_kg) filter (where site = 'bachhoaxanh')            as bhx,
       max(median_price_per_kg) filter (where site = 'lottemart')              as lotte,
       max(median_price_per_kg) filter (where site = 'cooponline')             as coop,
       max(median_price_per_kg) filter (where site = 'kingfoodmart')           as kingfood,
       max(median_price_per_kg) filter (where site = 'sieuthigo')              as go,
       (array_agg(site_name order by median_price_per_kg) filter (where median_price_per_kg is not null))[1] as re_nhat
from latest
group by category_name, sort_order
order by sort_order;

-- 5.2 Mỗi siêu thị rẻ nhất ở bao nhiêu nhóm hàng (đ/kg)
with latest as (
    select c.* from marts.mart_category_compare c
    join (select site, max(snapshot_date) as d from marts.mart_category_compare group by site) l
      on l.site = c.site and l.d = c.snapshot_date
    where c.median_price_per_kg is not null
), ranked as (
    select *, rank() over (partition by category_group order by median_price_per_kg) as hang
    from latest
)
select site_name as sieu_thi,
       count(*) filter (where hang = 1)                   as so_nhom_re_nhat,
       count(*)                                           as so_nhom_co_gia,
       round(avg(hang), 2)                                as hang_trung_binh
from ranked group by 1 order by 2 desc;

-- 5.3 Khuyến mãi theo siêu thị: % sản phẩm đang giảm, mức giảm TB, số sản phẩm giảm từ 50%
select p.site_name, p.snapshot_date, count(*) as dang_giam,
       round(avg(discount_pct), 1) as giam_tb,
       count(*) filter (where discount_pct >= 50) as giam_tu_50,
       count(*) filter (where is_flash_sale) as flash_sale
from marts.mart_promotion p
join (select site, max(snapshot_date) as d from marts.mart_promotion group by site) l
  on l.site = p.site and l.d = p.snapshot_date
group by 1, 2 order by 3 desc;

-- 5.4 Top 50 sản phẩm giảm sâu nhất (mọi siêu thị, ngày mới nhất của từng web)
select site_name, category_name, product_name, list_price_vnd, price_vnd, discount_pct, promo_start_date,
       promo_snapshots, product_url
from marts.mart_promotion p
join (select site, max(snapshot_date) as d from marts.mart_promotion group by site) l
  on l.site = p.site and l.d = p.snapshot_date
order by discount_pct desc, discount_vnd desc
limit 50;

-- 5.5 Chuỗi F&B: so sánh giá giữa 3 chuỗi
select s.site_name as chuoi, count(*) as so_mon, count(*) filter (where is_combo) as combo,
       percentile_cont(0.5) within group (order by price_vnd) filter (where not is_combo)::bigint as trung_vi_mon_le,
       percentile_cont(0.5) within group (order by price_vnd) filter (where is_combo)::bigint     as trung_vi_combo,
       min(price_vnd) as re_nhat, max(price_vnd) as dat_nhat
from marts.mart_fnb_menu m join marts.dim_site s using (site)
join (select site, max(snapshot_date) as d from marts.mart_fnb_menu group by site) l
  on l.site = m.site and l.d = m.snapshot_date
group by 1 order by 2 desc;

-- 5.6 Sản phẩm mới xuất hiện / biến mất khỏi web (dim_product)
select site, count(*) as tong, count(*) filter (where is_active) as con_ban,
       count(*) filter (where not is_active) as da_bien_mat,
       count(*) filter (where first_seen_date = last_seen_date) as moi_thay_1_lan
from marts.dim_product
group by 1 order by 2 desc;

-- 5.7 Lịch sử giá một sản phẩm (tìm theo tên)
select f.snapshot_date, p.site, p.product_name, f.price_vnd, f.list_price_vnd, f.discount_pct, f.price_change_type
from marts.fct_price_daily f join marts.dim_product p using (product_key)
where p.product_name ilike '%sữa tươi%'
order by p.product_name, f.snapshot_date;

-- 5.8 Chất lượng pipeline theo ngày (bảng dashboard "Chất lượng pipeline" đọc)
select * from marts.mart_crawl_quality order by snapshot_date desc, site;


-- =====================================================================================================
-- 6. KIỂM TRA CHẤT LƯỢNG DỮ LIỆU (dbt test đã chạy tự động; các câu dưới để xem nhanh bằng tay)
-- =====================================================================================================

-- 6.1 Trùng khóa ở raw (phải trả 0 dòng)
select site, category, product_id, snapshot_date, count(*)
from raw.fnb_product_snapshot
group by 1, 2, 3, 4 having count(*) > 1;

-- 6.2 Giá bất hợp lý: rỗng, <= 0, giá gốc < giá bán (phải trả 0 dòng)
select site, category, product_id, product_name, price, list_price, snapshot_date
from raw.fnb_product_snapshot
where price is null or price <= 0 or list_price < price;

-- 6.3 Sản phẩm có category_group không nằm trong 18 nhóm chuẩn (phải trả 0 dòng)
select distinct r.site, r.category, r.category_group
from raw.fnb_product_snapshot r
left join seeds.seed_category_groups g on g.category_group = r.category_group
where g.category_group is null;

-- 6.4 Độ "tươi" dữ liệu: lần nạp gần nhất của mỗi website cách đây bao lâu
select site, max(_loaded_at) as nap_gan_nhat, now() - max(_loaded_at) as cach_day
from raw.fnb_product_snapshot
group by 1 order by 3 desc;

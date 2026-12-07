-- Tách quy cách đóng gói và quy về ĐƠN GIÁ CHUẨN để so sánh giữa các sản phẩm / siêu thị:
--   khối lượng -> đ/kg, thể tích -> đ/lít, đếm được (trứng, cái, viên...) -> đ/đơn vị.
-- Nguồn chữ: tìm trong quy cách web ghi cạnh giá trước (chỉ Bách Hóa Xanh có, vd. "4 hộp 180ml"),
-- không thấy thì tìm trong tên sản phẩm (Lotte: "Lốc 24 Lon ... 320ml/Lon", "Gói 85G").
-- Thứ tự ưu tiên:
--   1. Ghi rõ "khối lượng x số lượng" hoặc ngược lại: "18G x 12 Gói", "12 Gói x 5G", "25G x 6 Cái",
--      kể cả không có chữ bao bì: "thùng 48x110ml", "180ml x 4"
--      (tránh nhân 2 lần khi tên ghi cả tổng: "Cappuccino 216G (18G x 12 Gói)")
--   2. Khối lượng / thể tích đầu tiên x số BAO BÌ ("Lốc 24 lon", "4 hộp") x số thùng ("3 thùng").
--      Số MIẾNG bên trong ("Gói 216g (12 cái)") KHÔNG nhân: 216g đã là tổng.
--   3. Hàng đếm: "Hộp 30 trứng" -> đ/quả; không có khối lượng mà có "6 viên" -> đ/viên.
-- Lưu ý regex PostgreSQL: \y = ranh giới từ, \m = đầu từ (tránh đọc "c7 bịch" thành 7 bịch).
-- Nạp TĂNG DẦN (incremental): tách quy cách bằng regex tốn thời gian và dữ liệu tăng mỗi ngày -> mỗi lượt chỉ
-- xử lý các ngày >= ngày mới nhất đã có trong bảng (tính lại cả ngày mới nhất vì trong ngày có thể nạp lại một
-- website), rồi xóa + chèn đúng các ngày đó (delete+insert theo snapshot_date). Muốn tính lại toàn bộ (vd. sửa
-- quy tắc tách): `dbt run -s int_product_pack_parsed+ --full-refresh`.
{{ config(
    materialized='incremental',
    incremental_strategy='delete+insert',
    unique_key='snapshot_date',
    on_schema_change='append_new_columns'
) }}
{% set containers = "lon|chai|hộp|hủ|hũ|gói|bịch|túi|ly|cốc|tô|chén|khay|lọ|tuýp|bao" %}
{% set pieces     = "cái|miếng|viên|thanh|que|cây|cuộn|vỉ" %}
{% set uom        = "kg|gram|gr|g|ml|lít|lit|l" %}
{% set num        = "\\d+(?:\\.\\d+)?" %}
{% set size_x_count_re = "\\m(" ~ num ~ ")\\s*(" ~ uom ~ ")\\s*x\\s*(\\d+)\\s*(" ~ containers ~ "|" ~ pieces ~ ")\\y" %}
{% set count_x_size_re = "\\m(\\d+)\\s*(" ~ containers ~ "|" ~ pieces ~ ")\\s*x\\s*(" ~ num ~ ")\\s*(" ~ uom ~ ")\\y" %}
{# dạng không có chữ bao bì: "48x110ml", "4 x 180ml" / "180ml x 48" (thường gặp ở thùng sữa, lốc nước) #}
{% set n_x_size_re  = "\\m(\\d{1,3})\\s*x\\s*(" ~ num ~ ")\\s*(" ~ uom ~ ")\\y" %}
{% set size_x_n_re  = "\\m(" ~ num ~ ")\\s*(" ~ uom ~ ")\\s*x\\s*(\\d{1,3})\\y" %}
{% set size_re      = "\\m(" ~ num ~ ")\\s*(" ~ uom ~ ")\\y" %}
{% set container_re = "\\m(\\d+)\\s*(" ~ containers ~ ")\\y" %}
{% set piece_re     = "\\m(\\d+)\\s*(" ~ pieces ~ ")\\y" %}
{% set outer_re     = "\\m(\\d+)\\s*(thùng|lốc|kiện)\\y" %}
{% set egg_re       = "\\m(\\d+)\\s*(trứng|quả)\\y" %}
{# số lượng ghi SAU chữ bao bì ở đầu tên (Siêu thị GO!): "Lô 4 sữa ... 180ml", "Lốc 4 sữa ...", "Thùng 24 nước ... chai
   300ml", "Hộp 6 yến sào ... 70ml". \y sau số để không đọc "Hộp 500g" thành 500 hộp. #}
{% set lead_re      = "^\\s*(lô|lốc|thùng|kiện|hộp|combo|bộ|set)\\s+(\\d{1,3})\\y" %}
{# lồng nhau: "Thùng 12 lô 4 sữa ... 180ml" = 48 hộp #}
{% set lead2_re     = "^\\s*(thùng|kiện)\\s+(\\d{1,3})\\s+(lô|lốc)\\s+(\\d{1,3})\\y" %}
{% set find = "coalesce(regexp_match(pack_txt, '%s'), regexp_match(name_txt, '%s'))" %}

with base as (
    select
        *,
        -- chuẩn hóa: dấu phẩy thập phân -> chấm; "5 gói x12g" / "5gói×12g" -> "5 gói x 12g";
        -- bỏ "số 73" (mã sản phẩm, vd. "Nui Barilla Số 73 Hộp 500g") để không đọc thành 73 hộp
        regexp_replace(regexp_replace(lower(replace(coalesce(pack_text, ''), ',', '.')),
            '\s*[x×]\s*(\d)', ' x \1', 'g'), 'số\s*\d+', ' ', 'g')                                       as pack_txt,
        regexp_replace(regexp_replace(lower(replace(product_name, ',', '.')),
            '\s*[x×]\s*(\d)', ' x \1', 'g'), 'số\s*\d+', ' ', 'g')                                       as name_txt
    from {{ ref('int_products_deduped') }}
    {% if is_incremental() %}
    where snapshot_date >= (select max(snapshot_date) from {{ this }})
    {% endif %}
),

matched as (
    select
        *,
        {{ find | format(size_x_count_re, size_x_count_re) }} as m_sxc,   -- [1] cỡ [2] đơn vị đo [3] số lượng
        {{ find | format(count_x_size_re, count_x_size_re) }} as m_cxs,   -- [1] số lượng [3] cỡ [4] đơn vị đo
        {{ find | format(n_x_size_re, n_x_size_re) }}         as m_nxs,   -- [1] số lượng [2] cỡ [3] đơn vị đo
        {{ find | format(size_x_n_re, size_x_n_re) }}         as m_sxn,   -- [1] cỡ [2] đơn vị đo [3] số lượng
        {{ find | format(size_re, size_re) }}                 as m_size,
        {{ find | format(container_re, container_re) }}       as m_container,
        {{ find | format(piece_re, piece_re) }}               as m_piece,
        {{ find | format(outer_re, outer_re) }}               as m_outer,
        {{ find | format(egg_re, egg_re) }}                   as m_egg,
        regexp_match(name_txt, '{{ lead_re }}')               as m_lead,   -- [1] bao bì [2] số lượng
        regexp_match(name_txt, '{{ lead2_re }}')              as m_lead2   -- [2] số thùng [4] số lô mỗi thùng
    from base
),

parsed as (
    select
        *,
        case when pack_txt ~ '{{ size_re }}' or pack_txt ~ '{{ container_re }}' then pack_txt else name_txt end
                                                                        as pack_source,   -- chữ đã dùng (để soát)
        (m_sxc is not null or m_cxs is not null or m_nxs is not null or m_sxn is not null)
                                                                        as is_explicit_multipack,
        coalesce(m_sxc[1], m_cxs[3], m_nxs[2], m_sxn[1], m_size[1])::numeric as unit_size,
        case coalesce(m_sxc[2], m_cxs[4], m_nxs[3], m_sxn[2], m_size[2])
            when 'kg' then 'kg'
            when 'gram' then 'g' when 'gr' then 'g' when 'g' then 'g'
            when 'ml' then 'ml'
            when 'lít' then 'l' when 'lit' then 'l' when 'l' then 'l'
        end                                                             as unit_size_uom,
        -- số đơn vị được nhân với cỡ: dạng ghi rõ; nếu không thì số bao bì, NHƯNG chỉ khi số bao bì
        -- đứng TRƯỚC khối lượng ("Lốc 24 lon 320ml", "4 hộp 180ml"). Đứng sau ("Hộp 272g (16 gói)")
        -- nghĩa là khối lượng đã là tổng -> không nhân.
        -- Số bao bì phải từ 1 đến 100: loại số trong tên thương hiệu ("Bia 1664 lon", "Tea 365 Chai").
        coalesce(m_sxc[3], m_cxs[1], m_nxs[1], m_sxn[3],
            case when m_container[1]::int not between 1 and 100 then null
                 when m_size is null
                   or (pack_txt ~ '{{ size_re }}'
                       and not (regexp_instr(pack_txt, '{{ container_re }}') > regexp_instr(pack_txt, '{{ size_re }}')))
                   or (pack_txt !~ '{{ size_re }}'
                       and not (regexp_instr(name_txt, '{{ container_re }}') > regexp_instr(name_txt, '{{ size_re }}')))
                 then m_container[1] end,
            -- "Lô 4 sữa ... 180ml": chỉ dùng khi không tìm được số lượng theo các cách trên (tránh nhân 2 lần
            -- "Thùng 24 lon 330ml") và không có số thùng/lốc ghi kiểu "2 thùng".
            -- Lô/lốc/thùng/kiện luôn là nhiều gói giống nhau. Hộp/combo/bộ chỉ nhân với hàng tính theo ml/lít
            -- ("Hộp 6 nước yến hũ 70ml"); hàng tính theo g thì khối lượng thường là tổng của cả hộp
            -- ("Hộp 4 trái kiwi 500g", "Hộp 12 cái bánh 300g") -> không nhân.
            case when m_outer is not null then null
                 when m_lead2[2]::int between 1 and 100 and m_lead2[4]::int between 2 and 100
                   then (m_lead2[2]::int * m_lead2[4]::int)::text
                 when m_lead[2]::int between 2 and 100
                  and name_txt !~ '^\s*\S+\s+\d+\s+(trái|quả)\y'          -- "Thùng 3 trái dứa 3.5kg": 3.5kg là tổng
                  and (m_lead[1] in ('lô', 'lốc', 'thùng', 'kiện')
                       or coalesce(m_sxc[2], m_cxs[4], m_nxs[3], m_sxn[2], m_size[2]) in ('ml', 'lít', 'lit', 'l'))
                   then m_lead[2] end
        )::int                                                          as multiplier,
        m_egg[1]::int                                                   as egg_count,
        m_piece[1]::int                                                 as inner_pieces
    from matched
),

measured as (
    select
        *,
        coalesce(m_outer[1]::int, 1) * coalesce(multiplier, 1)         as pack_count,
        case
            when egg_count is not null                      then 'count'   -- trứng: theo quả dù có ghi "size 60G"
            when unit_size_uom in ('g', 'kg')               then 'weight'
            when unit_size_uom in ('ml', 'l')               then 'volume'
            when multiplier is not null or inner_pieces is not null then 'count'
        end                                                             as measure_type
    from parsed
),

priced as (
    select
        *,
        case unit_size_uom when 'kg' then unit_size * 1000 when 'l' then unit_size * 1000 else unit_size end
            * pack_count                                                as total_base_qty,   -- tổng g hoặc ml
        case when measure_type = 'count'
             then coalesce(egg_count, case when multiplier is not null then pack_count end, inner_pieces)
        end                                                             as total_pieces
    from measured
)

select
    snapshot_date, site, product_key, product_id, product_name, product_url,
    category_code, category_group, category_count, all_category_codes, all_category_groups,
    price_vnd, list_price_vnd, discount_vnd, discount_pct, is_discounted,
    pack_text, pack_source, is_explicit_multipack,
    unit_size, unit_size_uom, pack_count, inner_pieces, egg_count,
    measure_type,
    case measure_type when 'weight' then total_base_qty end                  as total_grams,
    case measure_type when 'volume' then total_base_qty end                  as total_ml,
    total_pieces,
    -- đơn giá chuẩn: đ/kg, đ/lít, đ/đơn vị
    round(case measure_type
        when 'count' then price_vnd * 1.0 / nullif(total_pieces, 0)
        when 'weight' then price_vnd * 1000.0 / nullif(total_base_qty, 0)
        when 'volume' then price_vnd * 1000.0 / nullif(total_base_qty, 0) end)  as std_unit_price_vnd,       -- theo giá bán
    round(case measure_type
        when 'count' then list_price_vnd * 1.0 / nullif(total_pieces, 0)
        when 'weight' then list_price_vnd * 1000.0 / nullif(total_base_qty, 0)
        when 'volume' then list_price_vnd * 1000.0 / nullif(total_base_qty, 0) end) as std_unit_list_price_vnd, -- theo giá gốc
    case measure_type when 'weight' then 'kg' when 'volume' then 'lít' when 'count' then 'đơn vị' end
                                                                              as std_unit,
    web_unit_price_vnd, web_unit_price_per,
    is_flash_sale, purchase_limit, remaining_slots,
    barcode, rating, rating_count, view_count, store_code,
    loaded_at
from priced

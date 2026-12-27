-- Biến động chủng loại hàng: mỗi dòng là một sự kiện sản phẩm MỚI lên kệ hoặc NGỪNG bán (grain: site x product_key x change_type).
--   moi  : lần đầu xuất hiện, sau ngày theo dõi đầu tiên của web.
--   ngung: vắng mặt ít nhất k lần thu thập đủ liên tiếp tính đến lần gần nhất (vắng tạm rồi quay lại thì không tính);
--          change_date = ngày đầu tiên vắng mặt. k riêng từng web (var assort_min_absent), chọn là k nhỏ nhất để tỉ lệ
--          sản phẩm vắng >= k ngày rồi xuất hiện lại < 10% (đo lại 27/12/2026: Lotte 14,0% ở k=3, 12,4% ở k=5,
--          9,0% ở k=7; Co.op 15,4% ở k=5, 8,3% ở k=10 – mẫu nhỏ, 1/12 SP; GO! 52,6% ở k=3, 9,6% ở k=7; trước đó, đo
--          23/12: Lotte 5,8% ở k=3, Co.op 7,7% ở k=5). Bách Hóa Xanh ẨN sản phẩm hết hàng nên
--          vắng mặt != ngừng bán (k=10 vẫn 28% quay lại) -> không sinh sự kiện ngừng bán cho BHX (null trong var).
-- Chỉ dùng các ngày thu thập ĐỦ của từng web (số sản phẩm >= 90% trung vị của web), để không nhầm "cào thiếu" với
-- "ngừng bán". Bỏ Kingfoodmart: web chỉ tải được ~75% sản phẩm và tập tải được đổi theo ngày. GO! tính từ 12/12/2026
-- (trước đó cách thu thập còn thay đổi). Chuỗi F&B: món mới / món bỏ khỏi menu.
{% set min_absent = var('assort_min_absent', {'default': 3, 'lottemart': 7, 'cooponline': 10, 'sieuthigo': 7, 'bachhoaxanh': none}) %}
with obs as (
    select snapshot_date, site, product_key, category_group, null::text as menu_group, price_vnd
    from {{ ref('fct_price_daily') }}
    union all
    select snapshot_date, site, product_key, null::text, menu_group, price_vnd
    from {{ ref('mart_fnb_menu') }}
),

site_days as (
    select site, snapshot_date, count(*) as n_products
    from obs
    group by 1, 2
),

site_median as (
    select site, percentile_cont(0.5) within group (order by n_products) as med
    from site_days
    group by 1
),

valid_days as (
    select
        d.site,
        d.snapshot_date,
        row_number() over (partition by d.site order by d.snapshot_date) as day_no
    from site_days d
    join site_median m on m.site = d.site
    where d.n_products >= 0.9 * m.med
      and d.site <> 'kingfoodmart'
      and not (d.site = 'sieuthigo' and d.snapshot_date < date '2026-12-12')
),

site_span as (
    select site, min(snapshot_date) as first_day, max(day_no) as last_no
    from valid_days
    group by 1
),

life as (
    select
        o.site,
        o.product_key,
        min(o.snapshot_date) as first_seen,
        max(o.snapshot_date) as last_seen,
        max(v.day_no)        as last_seen_no
    from obs o
    join valid_days v on v.site = o.site and v.snapshot_date = o.snapshot_date
    group by 1, 2
),

events as (
    select l.site, l.product_key, 'moi' as change_type, l.first_seen as change_date, l.first_seen as ref_date
    from life l
    join site_span s on s.site = l.site
    where l.first_seen > s.first_day

    union all

    select l.site, l.product_key, 'ngung', nxt.snapshot_date, l.last_seen
    from life l
    join site_span s on s.site = l.site
    join valid_days nxt on nxt.site = l.site and nxt.day_no = l.last_seen_no + 1
    where s.last_no - l.last_seen_no >= case l.site
        {%- for site, k in min_absent.items() if site != 'default' and k is not none %} when '{{ site }}' then {{ k }}{% endfor %}
        else {{ min_absent['default'] }} end
      {%- for site, k in min_absent.items() if k is none %}
      and l.site <> '{{ site }}'{% endfor %}
)

select
    e.change_date,
    e.site,
    e.product_key,
    e.change_type,
    e.ref_date                          as observed_date,   -- ngày lấy thông tin sản phẩm (lần đầu / lần cuối thấy)
    o.category_group,
    o.menu_group,
    o.price_vnd
from events e
join obs o
  on o.site = e.site
 and o.product_key = e.product_key
 and o.snapshot_date = e.ref_date

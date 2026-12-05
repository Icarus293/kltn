-- Menu các chuỗi F&B (Lotteria, Domino's...) theo ngày (grain: snapshot_date x product_key): giá, combo,
-- khẩu phần, giá mỗi người (combo ghi "2 NGƯỜI"...) và biến động giá so với lần thu thập trước.
with unioned as (
    select * from {{ ref('stg_lotteria__menu') }}
    union all
    select * from {{ ref('stg_dominos__menu') }}
    union all
    select * from {{ ref('stg_tch__menu') }}
),

menu as (
    select
        *,
        lag(snapshot_date) over w                          as prev_snapshot_date,
        lag(price_vnd)     over w                          as prev_price_vnd,
        min(snapshot_date) over (partition by product_key) as first_seen_date
    from unioned
    window w as (partition by product_key order by snapshot_date)
)

select
    snapshot_date,
    product_key,
    site,
    product_id,
    product_name,
    product_url,
    menu_group,
    menu_groups,
    is_combo,
    serving_text,
    serves_people,
    price_vnd,
    list_price_vnd,
    discount_vnd,
    discount_pct,
    is_discounted,
    round(price_vnd * 1.0 / nullif(coalesce(serves_people, 1), 0))     as price_per_person_vnd,
    prev_snapshot_date,
    prev_price_vnd,
    price_vnd - prev_price_vnd                                          as price_change_vnd,
    round(100.0 * (price_vnd - prev_price_vnd) / nullif(prev_price_vnd, 0), 1) as price_change_pct,
    case
        when prev_snapshot_date is null then 'moi_xuat_hien'
        when price_vnd > prev_price_vnd then 'tang_gia'
        when price_vnd < prev_price_vnd then 'giam_gia'
        else 'khong_doi'
    end                                                                 as price_change_type,
    first_seen_date,
    loaded_at
from menu

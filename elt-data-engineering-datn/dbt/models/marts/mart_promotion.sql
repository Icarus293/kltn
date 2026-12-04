-- Sản phẩm đang khuyến mãi mỗi ngày (grain: snapshot_date x product_key, chỉ dòng có giảm giá),
-- kèm mức giảm, ngày bắt đầu đợt khuyến mãi hiện tại và số lần thu thập liên tiếp còn giảm giá.
-- Đợt khuyến mãi = chuỗi các lần thu thập LIÊN TIẾP của sản phẩm có giảm giá (gaps-and-islands).
with f as (
    select
        *,
        row_number() over (partition by product_key order by snapshot_date)
          - row_number() over (partition by product_key, is_discounted order by snapshot_date) as streak_grp
    from {{ ref('fct_price_daily') }}
),

streaks as (
    select
        *,
        min(snapshot_date) over (partition by product_key, is_discounted, streak_grp)  as promo_start_date,
        row_number()       over (partition by product_key, is_discounted, streak_grp
                                 order by snapshot_date)                              as promo_snapshots
    from f
)

select
    st.snapshot_date,
    st.product_key,
    st.site,
    s.site_name,
    st.category_group,
    c.category_name,
    p.product_name,
    p.product_url,
    st.price_vnd,
    st.list_price_vnd,
    st.discount_vnd,
    st.discount_pct,
    case
        when st.discount_pct >= 50 then '4. từ 50%'
        when st.discount_pct >= 30 then '3. 30–49%'
        when st.discount_pct >= 10 then '2. 10–29%'
        else '1. dưới 10%'
    end                                                     as discount_tier,
    st.is_flash_sale,
    st.purchase_limit,
    st.remaining_slots,
    st.std_unit_price_vnd,
    st.std_unit_list_price_vnd,
    st.std_unit,
    st.promo_change_type,
    st.promo_start_date,
    st.promo_snapshots          -- số lần thu thập liên tiếp đang giảm giá (tính cả hôm nay)
from streaks st
join {{ ref('dim_product') }} p on p.product_key = st.product_key
join {{ ref('dim_site') }} s on s.site = st.site
join {{ ref('dim_category') }} c on c.category_group = st.category_group
where st.is_discounted

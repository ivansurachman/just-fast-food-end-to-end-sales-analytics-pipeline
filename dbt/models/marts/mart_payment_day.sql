-- Mart for payment method composition: total orders, completed orders, and net sales per day.
--
-- Grain: one row per (order_date, payment_method). Stores numerators only so percentages across any
-- filtered date window are computed accurately at query time.
{{ config(
    materialized='incremental',
    incremental_strategy='delete+insert',
    unique_key='order_date'
) }}

with orders as (

    select * from {{ ref('fact_order') }}
    {% if is_incremental() %}
    where cast(order_ts_local as date) between {{ window_start_sql() }} and {{ run_date_sql() }}
    {% endif %}

),

daily as (

    select
        cast(order_ts_local as date) as order_date,
        payment_method,
        count(*) as total_orders,
        count(*) filter (where status_final = 'completed') as completed_orders,
        coalesce(sum(net_amount) filter (where status_final = 'completed'), 0) as net_amount
    from orders
    group by 1, 2

)

select
    order_date,
    payment_method,
    cast(total_orders as bigint) as total_orders,
    cast(completed_orders as bigint) as completed_orders,
    cast(net_amount as bigint) as net_amount
from daily

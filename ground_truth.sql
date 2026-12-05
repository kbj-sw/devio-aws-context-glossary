-- 業務定義（docs/sales-glossary.md）どおりに手元の DuckDB で正解を出す
CREATE VIEW customers AS SELECT * FROM 'data/customers/customers.parquet';
CREATE VIEW orders AS SELECT * FROM 'data/orders/orders.parquet';
CREATE VIEW net_orders AS
SELECT o.*, c.region, c.customer_type, o.amount - o.discount_amount AS net_amount
FROM orders o JOIN customers c USING (customer_id)
WHERE o.order_status = 'completed' AND o.sales_channel <> 'test' AND c.customer_type <> 'employee';

-- Q1: 今期上期（2026-04-01〜2026-09-30）の純売上を地域別に
SELECT region, sum(net_amount) AS net_sales
FROM net_orders WHERE order_date BETWEEN DATE '2026-04-01' AND DATE '2026-09-30'
GROUP BY region ORDER BY region;

-- 参考: 定義を無視して amount を単純合計した場合
SELECT c.region, sum(o.amount) AS gross_amount
FROM orders o JOIN customers c USING (customer_id)
WHERE o.order_date BETWEEN DATE '2026-04-01' AND DATE '2026-09-30'
GROUP BY c.region ORDER BY c.region;

-- Q2: アクティブ顧客数
SELECT count(DISTINCT customer_id) AS active_customers
FROM net_orders WHERE order_date >= DATE '2026-09-01';

-- Q3: 休眠顧客のうち法人顧客
SELECT customer_id, max(order_date) AS last_order_date
FROM net_orders
WHERE customer_type = 'corp'
GROUP BY customer_id HAVING max(order_date) < DATE '2026-06-03'
ORDER BY customer_id;

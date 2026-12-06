CREATE TABLE customers (id int, name text, city text, since date) DISTRIBUTED BY (id);

INSERT INTO customers VALUES
  (1, 'Ann', 'Moscow', DATE '2024-03-15'),
  (2, 'Boris', 'Piter', DATE '2023-07-01'),
  (3, 'Cara', 'Kazan', DATE '2025-01-20');

CREATE TABLE orders (id int, customer_id int, amount numeric(10,2), placed date) DISTRIBUTED BY (id);

INSERT INTO orders VALUES
  (1, 1, 120.50, DATE '2026-11-05'),
  (2, 2, 300.00, DATE '2026-11-12'),
  (3, 1, 45.25, DATE '2026-11-20'),
  (4, 3, 99.99, DATE '2026-11-25'),
  (5, 2, 15.10, DATE '2026-11-28');

UPDATE customers AS c SET city = 'SPb' FROM orders AS o WHERE c.id = o.customer_id AND o.id = 2;

CREATE TABLE report_gp AS
SELECT c.city,
       CAST('2026-12-01' AS DATE) - 30 AS window_from,
       md5(c.name) AS name_hash,
       count(*) AS cnt,
       sum(o.amount) AS total
FROM customers c JOIN orders o ON o.customer_id = c.id
GROUP BY c.city, c.name;

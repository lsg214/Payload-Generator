-- Sample data. Every row exists to make at least one flow in ANSWER_KEY.md reachable.

-- CUSTOMER
INSERT INTO CUSTOMER (CUSTOMER_ID, NAME, EMAIL, STATUS, TIER, CREDIT_LIMIT) VALUES
 (1001, 'Alice Standard',   'alice@example.com', 'ACTIVE',    'STANDARD',      0.00),
 (1002, 'Bob Premium',      'bob@example.com',   'ACTIVE',    'PREMIUM',       0.00),
 (1003, 'Carol Corporate',  'carol@example.com', 'ACTIVE',    'CORPORATE', 50000.00),
 (1004, 'Dave Inactive',    'dave@example.com',  'INACTIVE',  'STANDARD',      0.00),
 (1005, 'Erin Suspended',   'erin@example.com',  'SUSPENDED', 'PREMIUM',       0.00),
 (1006, 'Frank LowCredit',  'frank@example.com', 'ACTIVE',    'CORPORATE',  1000.00);

-- PRODUCT
INSERT INTO PRODUCT (PRODUCT_ID, NAME, PRICE, STOCK, ACTIVE) VALUES
 ('PROD100', 'Wireless Mouse',      25.00, 500, TRUE),
 ('PROD200', 'Mechanical Keyboard', 80.00,   3, TRUE),
 ('PROD300', '4K Monitor',         300.00,   0, TRUE),
 ('PROD400', 'Legacy Webcam',       40.00,  50, FALSE),
 ('PROD500', 'Laptop',            2000.00,  20, TRUE);

-- COUPON
INSERT INTO COUPON (CODE, DISCOUNT_PERCENT, EXPIRES_ON, ACTIVE) VALUES
 ('SAVE10',     10, '2030-12-31', TRUE),
 ('EXPIRED5',    5, '2025-01-01', TRUE),
 ('DISABLED20', 20, '2030-12-31', FALSE);

-- ORDERS (existing orders used by GET and cancel flows)
INSERT INTO ORDERS (ORDER_ID, CUSTOMER_ID, CART_ID, ORDER_TYPE, STATUS, PAYMENT_METHOD, PAYMENT_REFERENCE,
                    SHIPPING_ADDRESS, COUPON_CODE, SUBTOTAL, DISCOUNT, TOTAL, CREATED_AT) VALUES
 (5001, 1001, 'CART-OLD-1', 'STANDARD', 'PLACED',    'CARD',    'PAY-5001', '1 Main St, Austin, TX',     NULL,  50.00,  0.00,  50.00, '2026-12-01 10:00:00'),
 (5002, 1003, 'CART-OLD-2', 'BULK',     'PLACED',    'INVOICE', NULL,       '9 Corporate Way, Dallas, TX', NULL, 1500.00, 0.00, 1500.00, '2026-12-02 10:00:00'),
 (5003, 1001, 'CART-OLD-3', 'STANDARD', 'SHIPPED',   'CARD',    'PAY-5003', '1 Main St, Austin, TX',     NULL,  80.00,  0.00,  80.00, '2026-11-20 10:00:00'),
 (5004, 1002, 'CART-OLD-4', 'STANDARD', 'CANCELLED', 'CARD',    'PAY-5004', '5 Oak Ave, Houston, TX',    NULL,  25.00,  2.50,  22.50, '2026-11-25 10:00:00');

INSERT INTO ORDER_ITEM (ORDER_ITEM_ID, ORDER_ID, PRODUCT_ID, QUANTITY, UNIT_PRICE) VALUES
 (9001, 5001, 'PROD100',  2,  25.00),
 (9002, 5002, 'PROD100', 60,  25.00),
 (9003, 5003, 'PROD200',  1,  80.00),
 (9004, 5004, 'PROD100',  1,  25.00);

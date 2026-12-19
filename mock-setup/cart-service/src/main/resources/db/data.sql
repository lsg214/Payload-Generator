-- Open carts that, when checked out, reach specific POST /orders flows in order-service.
INSERT INTO CART (CART_ID, CUSTOMER_ID, STATUS) VALUES
 ('CART-1', 1001, 'OPEN'),         -- standard customer, 2 mice          -> O1-P1 (CARD) / O1-N9 (INVOICE)
 ('CART-2', 1002, 'OPEN'),         -- premium customer, 2 mice           -> O1-P2
 ('CART-3', 1003, 'OPEN'),         -- corporate, 60 mice (becomes BULK)  -> O1-P4 (INVOICE)
 ('CART-4', 1004, 'OPEN'),         -- inactive customer                  -> O1-N2
 ('CART-5', 1001, 'OPEN'),         -- 1 monitor with 0 stock             -> O1-N7
 ('CART-6', 1001, 'OPEN'),         -- 6 laptops, 12000 total             -> O1-N11 (CARD)
 ('CART-7', 1001, 'CHECKED_OUT');  -- already checked out (rejected by cart-service itself)

INSERT INTO CART_ITEM (CART_ITEM_ID, CART_ID, PRODUCT_ID, QUANTITY) VALUES
 (1, 'CART-1', 'PROD100',  2),
 (2, 'CART-2', 'PROD100',  2),
 (3, 'CART-3', 'PROD100', 60),
 (4, 'CART-4', 'PROD100',  1),
 (5, 'CART-5', 'PROD300',  1),
 (6, 'CART-6', 'PROD500',  6),
 (7, 'CART-7', 'PROD100',  1);

# Upstream and database analysis: order-service

Target service: **order-service** (database `order_db`). Other services scanned: cart-service, customer-portal-service, payment-service.

## Summary

| Endpoint | Upstream service | Payload fields | Checked against DB | DB columns that decide branches | Fields not used by logic |
|---|---|---|---|---|---|
| `POST /orders` | cart-service | 8 | 4 | 9 | - |
| `GET /orders/{orderId}` | customer-portal-service | 2 | 2 | 1 | - |
| `PUT /orders/{orderId}/cancel` | customer-portal-service | 3 | 2 | 4 | body:reason |

---

## `POST /orders`

Handler: `OrderController.createOrder` (order-service/src/main/java/com/example/orderservice/web/OrderController.java:30)

### 1. Upstream service

- **cart-service** through `OrderClient.placeOrder` (cart-service/src/main/java/com/example/cartservice/client/OrderClient.java:16), called from its `POST /carts/{cartId}/checkout` endpoint (cart-service/src/main/java/com/example/cartservice/web/CheckoutController.java:27).

### 2. Payload fields and where the upstream gets them

| Field | Type | Rules | Where the upstream gets it | Checked against T5's DB | How T5 uses it |
|---|---|---|---|---|---|
| `cartId` (body) | `String` | @NotBlank<br>@Size(max=40) | **Upstream database**: cart_db.CART.CART_ID; path variable 'cartId' of POST /carts/{cartId}/checkout | no | stored in ORDERS.CART_ID<br>sent to payment-service POST /payments/charge as 'cartId' |
| `customerId` (body) | `Long` | @NotNull | **Upstream database**: cart_db.CART.CUSTOMER_ID | looked up in CUSTOMER (by CUSTOMER_ID) | stored in ORDERS.CUSTOMER_ID<br>sent to payment-service POST /payments/charge as 'customerId' |
| `orderType` (body) | `OrderType` | @NotNull<br>one of STANDARD/BULK | **Computed by upstream**: config cart.bulk-threshold = 50; cart_db.CART_ITEM.QUANTITY | no | decides a branch<br>stored in ORDERS.ORDER_TYPE |
| `items[].productId` (body) | `String` | @NotBlank | **Upstream database**: cart_db.CART_ITEM.PRODUCT_ID | looked up in PRODUCT (by PRODUCT_ID) | - |
| `items[].quantity` (body) | `Integer` | @NotNull<br>@Min(value=1)<br>@Max(value=100) | **Upstream database**: cart_db.CART_ITEM.QUANTITY | compared with PRODUCT.STOCK | decides a branch<br>updates PRODUCT.STOCK via Product.reduceStock() |
| `shippingAddress` (body) | `String` | @NotBlank<br>@Size(max=255) | **UI input passed through**: request body field 'shippingAddress' of POST /carts/{cartId}/checkout | no | stored in ORDERS.SHIPPING_ADDRESS |
| `couponCode` (body) | `String` | @Size(max=30) | **UI input passed through**: request body field 'couponCode' of POST /carts/{cartId}/checkout | looked up in COUPON (by CODE) | decides a branch<br>stored in ORDERS.COUPON_CODE |
| `paymentMethod` (body) | `PaymentMethod` | @NotNull<br>one of CARD/INVOICE | **UI input passed through**: request body field 'paymentMethod' of POST /carts/{cartId}/checkout | no | decides a branch<br>stored in ORDERS.PAYMENT_METHOD |

### 3. Data T5 pulls from its own database

| Table.column | How it is used | Written |
|---|---|---|
| `COUPON.ACTIVE` | decides a branch |  |
| `COUPON.CODE` | lookup key, row must exist (from couponCode) |  |
| `COUPON.DISCOUNT_PERCENT` | decides a branch |  |
| `COUPON.EXPIRES_ON` | decides a branch |  |
| `CUSTOMER.CREDIT_LIMIT` | decides a branch |  |
| `CUSTOMER.CUSTOMER_ID` | lookup key, row must exist (from customerId) |  |
| `CUSTOMER.STATUS` | decides a branch |  |
| `CUSTOMER.TIER` | decides a branch |  |
| `ORDERS.DISCOUNT` | written | yes |
| `ORDERS.PAYMENT_REFERENCE` | written | yes |
| `ORDERS.SUBTOTAL` | written | yes |
| `ORDERS.TOTAL` | written | yes |
| `PRODUCT.ACTIVE` | decides a branch |  |
| `PRODUCT.PRICE` | decides a branch |  |
| `PRODUCT.PRODUCT_ID` | lookup key, row must exist (from items[].productId) |  |
| `PRODUCT.STOCK` | compared with items[].quantity<br>decides a branch | yes |

**Other data sources**

- Config `orders.bulk.min-quantity` = `50` (decides a branch)
- Config `orders.premium.discount-percent` = `10` (decides a branch)
- Downstream **payment-service** `POST /payments/charge`, sent customerId, cartId; its response decides a branch (order-service/src/main/java/com/example/orderservice/client/PaymentClient.java:13)

**Counts**

- Payload fields: 8, all sent by cart-service
- Checked against T5's database: 4
- Database columns that decide a branch: 9 (COUPON.ACTIVE, COUPON.DISCOUNT_PERCENT, COUPON.EXPIRES_ON, CUSTOMER.CREDIT_LIMIT, CUSTOMER.STATUS, CUSTOMER.TIER, PRODUCT.ACTIVE, PRODUCT.PRICE, PRODUCT.STOCK)
- Tables looked up: COUPON, CUSTOMER, PRODUCT; tables written: ORDERS, PRODUCT

<sub>Code walked: OrderController.createOrder(CreateOrderRequest) → OrderService.createOrder(CreateOrderRequest) → OrderService.percentOf(BigDecimal, int)</sub>

---

## `GET /orders/{orderId}`

Handler: `OrderController.getOrder` (order-service/src/main/java/com/example/orderservice/web/OrderController.java:37)

### 1. Upstream service

- **customer-portal-service** through `OrderClient.getOrder` (customer-portal-service/src/main/java/com/example/portal/client/OrderClient.java:19), called from its `GET /my/orders/{orderId}` endpoint (customer-portal-service/src/main/java/com/example/portal/web/MyOrdersController.java:30).

### 2. Payload fields and where the upstream gets them

| Field | Type | Rules | Where the upstream gets it | Checked against T5's DB | How T5 uses it |
|---|---|---|---|---|---|
| `orderId` (path) | `Long` | required | **UI input passed through**: path variable 'orderId' of GET /my/orders/{orderId} | looked up in ORDERS (by ORDER_ID) | - |
| `customerId` (query) | `Long` | required | **Request header (caller/session)**: request header 'X-Customer-Id' of GET /my/orders/{orderId} | compared with ORDERS.CUSTOMER_ID | decides a branch |

### 3. Data T5 pulls from its own database

| Table.column | How it is used | Written |
|---|---|---|
| `ORDERS.CUSTOMER_ID` | compared with customerId<br>decides a branch |  |
| `ORDERS.ORDER_ID` | lookup key, row must exist (from orderId) |  |

**Counts**

- Payload fields: 2, all sent by customer-portal-service
- Checked against T5's database: 2
- Database columns that decide a branch: 1 (ORDERS.CUSTOMER_ID)
- Tables looked up: ORDERS; tables written: none

<sub>Code walked: OrderController.getOrder(Long, Long) → OrderService.getOrder(Long, Long) → OrderService.loadOwnedOrder(Long, Long)</sub>

---

## `PUT /orders/{orderId}/cancel`

Handler: `OrderController.cancelOrder` (order-service/src/main/java/com/example/orderservice/web/OrderController.java:43)

### 1. Upstream service

- **customer-portal-service** through `OrderClient.cancelOrder` (customer-portal-service/src/main/java/com/example/portal/client/OrderClient.java:23), called from its `POST /my/orders/{orderId}/cancel` endpoint (customer-portal-service/src/main/java/com/example/portal/web/MyOrdersController.java:36).

### 2. Payload fields and where the upstream gets them

| Field | Type | Rules | Where the upstream gets it | Checked against T5's DB | How T5 uses it |
|---|---|---|---|---|---|
| `orderId` (path) | `Long` | required | **UI input passed through**: path variable 'orderId' of POST /my/orders/{orderId}/cancel | looked up in ORDERS (by ORDER_ID) | - |
| `customerId` (body) | `Long` | @NotNull | **Request header (caller/session)**: request header 'X-Customer-Id' of POST /my/orders/{orderId}/cancel | compared with ORDERS.CUSTOMER_ID | decides a branch |
| `reason` (body) | `String` | @NotBlank<br>@Size(max=200) | **UI input passed through**: request body field 'reason' of POST /my/orders/{orderId}/cancel | no | **not used by T5's logic** (only validated) |

### 3. Data T5 pulls from its own database

| Table.column | How it is used | Written |
|---|---|---|
| `ORDERS.CUSTOMER_ID` | compared with customerId<br>decides a branch |  |
| `ORDERS.ORDER_ID` | lookup key, row must exist (from orderId) |  |
| `ORDERS.PAYMENT_METHOD` | decides a branch |  |
| `ORDERS.PAYMENT_REFERENCE` | decides a branch |  |
| `ORDERS.STATUS` | decides a branch | yes |
| `ORDERS.TOTAL` | read (calculation, storage or downstream) |  |
| `ORDER_ITEM.QUANTITY` | read (calculation, storage or downstream) |  |
| `PRODUCT.STOCK` | written | yes |

**Other data sources**

- Downstream **payment-service** `POST /payments/refund`, sent paymentReference, amount (order-service/src/main/java/com/example/orderservice/client/PaymentClient.java:16)

**Counts**

- Payload fields: 3, all sent by customer-portal-service
- Checked against T5's database: 2
- Database columns that decide a branch: 4 (ORDERS.CUSTOMER_ID, ORDERS.PAYMENT_METHOD, ORDERS.PAYMENT_REFERENCE, ORDERS.STATUS)
- Tables looked up: ORDERS; tables written: ORDERS, PRODUCT
- Not used by T5's logic: body:reason

<sub>Code walked: OrderController.cancelOrder(Long, CancelOrderRequest) → OrderService.cancelOrder(Long, CancelOrderRequest) → OrderService.loadOwnedOrder(Long, Long)</sub>

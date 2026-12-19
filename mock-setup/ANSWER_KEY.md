# Answer key: order-service (T5)

This is what the payload generator should find when it analyzes `order-service`. It covers the
three tasks from the meeting for every endpoint:

1. **Identify the upstream service** (one level up only)
2. **Identify the payload data that comes from that upstream service**
3. **Identify the data that comes from T5's own database tables**

It also lists every business flow (positive and negative) with a payload that triggers it.
Each flow has a matching automated test in `OrderFlowsTest.java` (same flow ID).

---

## Summary

| Endpoint | Upstream (T4) | Positive flows | Negative flows | Validation | Payload fields | Fields checked against T5's DB | DB columns that decide the flow |
|---|---|---|---|---|---|---|---|
| `POST /orders` (O1) | cart-service | 4 | 11 | 1 | 8 | 4 | 9 |
| `GET /orders/{orderId}` (O2) | customer-portal-service | 1 | 2 | 1 | 2 | 2 | 1 |
| `PUT /orders/{orderId}/cancel` (O3) | customer-portal-service | 2 | 4 | 1 | 3 | 2 | 4 |
| **Total** | | **7** | **17** | **3** | | | |

**Source categories used below**

| Category | Meaning |
|---|---|
| Upstream | Sent by the upstream service in the request; T5 uses it as-is |
| Upstream, checked against DB | Sent by the upstream, but T5 looks it up and it must match a row |
| Database | Read by T5 from its own tables (never in the payload) |
| Downstream | Returned by a service T5 calls (payment-service) |
| Config | From `application.yml` |
| Computed | Calculated in T5's code from other values |

---

## O1. `POST /orders`

### Task 1: Upstream service

**cart-service**. Evidence: `cart-service/.../client/OrderClient.java` declares
`@FeignClient(name = "order-service")` with `@PostMapping("/orders")`. The payload is built in
`cart-service/.../service/CheckoutService.java`.

### Task 2: Payload fields and where the upstream gets them

| # | Field | Rules (from `CreateOrderRequest`) | Category | Where cart-service gets it |
|---|---|---|---|---|
| 1 | `cartId` | `@NotBlank`, max 40 | Upstream | `cart_db.CART.CART_ID` |
| 2 | `customerId` | `@NotNull` | Upstream, checked against DB | `cart_db.CART.CUSTOMER_ID` |
| 3 | `orderType` | `@NotNull`, `STANDARD` or `BULK` | Upstream | Computed by cart-service: `BULK` if total `CART_ITEM.QUANTITY` ≥ `cart.bulk-threshold` (50) |
| 4 | `items[].productId` | `@NotBlank` | Upstream, checked against DB | `cart_db.CART_ITEM.PRODUCT_ID` |
| 5 | `items[].quantity` | `@NotNull`, 1–100 | Upstream, checked against DB | `cart_db.CART_ITEM.QUANTITY` |
| 6 | `shippingAddress` | `@NotBlank`, max 255 | Upstream | UI checkout form |
| 7 | `couponCode` | optional, max 30 | Upstream, checked against DB | UI checkout form |
| 8 | `paymentMethod` | `@NotNull`, `CARD` or `INVOICE` | Upstream | UI checkout form |

**Count:** 8 fields from upstream. Of those, 4 come from the upstream's own database (`cart_db`),
1 is computed by the upstream, and 3 come from the UI. 4 of the 8 are checked against T5's database:
3 must match a row (`customerId`, `productId`, `couponCode`) and `quantity` is compared with `PRODUCT.STOCK`.

### Task 3: Data T5 pulls from its own database (`order_db`)

| Table.column | Looked up by | Used for | Flows it decides |
|---|---|---|---|
| `CUSTOMER` (row exists) | `customerId` | Customer must exist | N1 |
| `CUSTOMER.STATUS` | `customerId` | Must be `ACTIVE` | N2 |
| `CUSTOMER.TIER` | `customerId` | BULK and INVOICE need `CORPORATE`; `PREMIUM` gets 10% off | P2, P4, N3, N9 |
| `CUSTOMER.CREDIT_LIMIT` | `customerId` | INVOICE total must not exceed it | P4, N10 |
| `PRODUCT` (row exists) | `productId` | Product must exist | N5 |
| `PRODUCT.ACTIVE` | `productId` | Product must still be sold | N6 |
| `PRODUCT.STOCK` | `productId` | Must be ≥ `quantity` | N7 |
| `PRODUCT.PRICE` | `productId` | Subtotal, so it drives credit-limit and payment outcomes | N10, N11 |
| `COUPON` (row exists), `.ACTIVE`, `.EXPIRES_ON` | `couponCode` | Coupon must exist, be active and not expired | P3, N8 |
| `COUPON.DISCOUNT_PERCENT` | `couponCode` | Discount amount | P3 |

`PRODUCT.NAME` is also read, but only to fill the response.

**Count:** 9 database columns decide the flow (STATUS, TIER, CREDIT_LIMIT, ACTIVE, STOCK, PRICE,
coupon ACTIVE, EXPIRES_ON, DISCOUNT_PERCENT), plus 3 existence lookups by key.

**Other sources**

| Source | Item | Used for |
|---|---|---|
| Downstream | `payment-service POST /payments/charge` → `status` | `DECLINED` → N11; only called when `paymentMethod = CARD` |
| Config | `orders.bulk.min-quantity = 50` | N4 |
| Config | `orders.premium.discount-percent = 10` | P2 |
| Computed | total quantity, subtotal, discount, total | N4, N10, N11 |

**Writes:** inserts into `ORDERS` and `ORDER_ITEM`; reduces `PRODUCT.STOCK`.

**Sufficiency:** every value that decides a flow has a source, so the data is sufficient. To
practise the "insufficient data" case, add a check on a column that doesn't exist, such as a
loyalty level that is in neither the payload nor any table.

### Flows

The checks run in this order, so each flow assumes every earlier check passed:
customer exists → active → bulk rules → products (exist, active, stock) → coupon → payment method → charge.

| ID | Type | What makes it happen | Response |
|---|---|---|---|
| O1-P1 | Positive | Active STANDARD customer, products in stock, no coupon, `CARD`, charge approved | 201, total = subtotal |
| O1-P2 | Positive | Same as P1 but customer `TIER = PREMIUM` | 201, 10% discount |
| O1-P3 | Positive | Valid coupon (exists, active, not expired) | 201, coupon discount |
| O1-P4 | Positive | `BULK`, CORPORATE, ≥ 50 units, `INVOICE`, total ≤ credit limit | 201, no payment call |
| O1-N1 | Negative | `customerId` not in CUSTOMER | 404 `CUSTOMER_NOT_FOUND` |
| O1-N2 | Negative | `CUSTOMER.STATUS` is `INACTIVE` or `SUSPENDED` | 422 `CUSTOMER_NOT_ACTIVE` |
| O1-N3 | Negative | `BULK` and tier is not CORPORATE | 422 `BULK_REQUIRES_CORPORATE` |
| O1-N4 | Negative | `BULK`, CORPORATE, fewer than 50 units | 422 `BULK_MIN_QUANTITY` |
| O1-N5 | Negative | `productId` not in PRODUCT | 404 `PRODUCT_NOT_FOUND` |
| O1-N6 | Negative | `PRODUCT.ACTIVE = false` | 422 `PRODUCT_UNAVAILABLE` |
| O1-N7 | Negative | `quantity` > `PRODUCT.STOCK` | 409 `OUT_OF_STOCK` |
| O1-N8 | Negative | Coupon missing, inactive or expired | 422 `INVALID_COUPON` |
| O1-N9 | Negative | `INVOICE` and tier is not CORPORATE | 422 `PAYMENT_METHOD_NOT_ALLOWED` |
| O1-N10 | Negative | `INVOICE`, CORPORATE, total > `CREDIT_LIMIT` | 422 `CREDIT_LIMIT_EXCEEDED` |
| O1-N11 | Negative | `CARD` and payment-service returns `DECLINED` (stub declines > 10,000) | 402 `PAYMENT_DECLINED` |
| O1-V1 | Validation | Missing/invalid field (e.g. no `shippingAddress`, `quantity` 0, unknown enum) | 400 `VALIDATION_ERROR` |

Some flows have **more than one data case for the same branch**: N2 (INACTIVE or SUSPENDED),
N7 (zero stock or not enough stock), N8 (missing, expired or disabled coupon). A good tool
should report one flow with several ways to trigger it.

**O1-N4 can't be reached through the real upstream.** cart-service only sends `BULK` when the cart
has 50+ units, so the "bulk below minimum" branch is reachable only with a hand-built payload.
This is a useful test of whether the tool considers what the upstream actually sends.

### Triggering payloads

All share `"cartId":"CART-TEST"` and `"shippingAddress":"1 Main St, Austin, TX"` unless noted.
"Via upstream" shows which cart reaches the flow through `POST /carts/{cartId}/checkout`.

| ID | Payload (changing fields) | Required data | Via upstream |
|---|---|---|---|
| O1-P1 | `customerId 1001`, `STANDARD`, `PROD100 × 2`, `CARD` | 1001 active STANDARD; PROD100 stock 500 | CART-1 + CARD |
| O1-P2 | `customerId 1002`, `STANDARD`, `PROD100 × 2`, `CARD` | 1002 PREMIUM → total 45.00 | CART-2 + CARD |
| O1-P3 | `customerId 1001`, `PROD200 × 1`, `couponCode SAVE10`, `CARD` | SAVE10 active to 2030 → total 72.00 | CART-1 + SAVE10 |
| O1-P4 | `customerId 1003`, `BULK`, `PROD100 × 60`, `INVOICE` | 1003 CORPORATE, limit 50,000 → total 1,500.00 | CART-3 + INVOICE |
| O1-N1 | `customerId 9999` | no such customer | none |
| O1-N2 | `customerId 1004` (or 1005) | 1004 INACTIVE, 1005 SUSPENDED | CART-4 |
| O1-N3 | `customerId 1001`, `BULK`, `PROD100 × 60` | 1001 is STANDARD | none in sample data |
| O1-N4 | `customerId 1003`, `BULK`, `PROD100 × 10`, `INVOICE` | below 50 units | unreachable (see above) |
| O1-N5 | `PROD999` | no such product | none |
| O1-N6 | `PROD400` | PROD400 `ACTIVE = false` | none |
| O1-N7 | `PROD300 × 1` (or `PROD200 × 5`) | PROD300 stock 0; PROD200 stock 3 | CART-5 |
| O1-N8 | `couponCode NOPE` / `EXPIRED5` / `DISABLED20` | EXPIRED5 ended 2025-01-01; DISABLED20 inactive | any cart + bad coupon |
| O1-N9 | `customerId 1001`, `INVOICE` | 1001 is STANDARD | CART-1 + INVOICE |
| O1-N10 | `customerId 1006`, `PROD500 × 1`, `INVOICE` | 1006 CORPORATE, limit 1,000; total 2,000 | none |
| O1-N11 | `customerId 1001`, `PROD500 × 6`, `CARD` | total 12,000 > stub limit 10,000 | CART-6 + CARD |

Full example (O1-P1):

```json
{
  "cartId": "CART-TEST",
  "customerId": 1001,
  "orderType": "STANDARD",
  "items": [{ "productId": "PROD100", "quantity": 2 }],
  "shippingAddress": "1 Main St, Austin, TX",
  "couponCode": null,
  "paymentMethod": "CARD"
}
```

---

## O2. `GET /orders/{orderId}?customerId=`

### Task 1: Upstream service

**customer-portal-service**. Evidence: `customer-portal-service/.../client/OrderClient.java`,
`@GetMapping("/orders/{orderId}")`.

### Task 2: Request data and where the upstream gets it

| # | Field | Where | Category | Where the portal gets it |
|---|---|---|---|---|
| 1 | `orderId` | path | Upstream, checked against DB | URL the customer opened in the UI |
| 2 | `customerId` | query parameter, required | Upstream, checked against DB | Logged-in session (`X-Customer-Id` header) |

### Task 3: Data T5 pulls from its database

| Table.column | Used for | Flows |
|---|---|---|
| `ORDERS` (row exists) | Order must exist | N1 |
| `ORDERS.CUSTOMER_ID` | Must equal `customerId` | N2 |

`ORDER_ITEM` and `PRODUCT.NAME` are read only to build the response.

### Flows

| ID | Type | What makes it happen | Request | Response |
|---|---|---|---|---|
| O2-P1 | Positive | Order exists and belongs to the customer | `/orders/5001?customerId=1001` | 200 |
| O2-N1 | Negative | No such order | `/orders/9999?customerId=1001` | 404 `ORDER_NOT_FOUND` |
| O2-N2 | Negative | Order belongs to someone else | `/orders/5001?customerId=1002` | 403 `NOT_ORDER_OWNER` |
| O2-V1 | Validation | `customerId` missing | `/orders/5001` | 400 `VALIDATION_ERROR` |

---

## O3. `PUT /orders/{orderId}/cancel`

### Task 1: Upstream service

**customer-portal-service**. Evidence: `customer-portal-service/.../client/OrderClient.java`,
`@PutMapping("/orders/{orderId}/cancel")`.

### Task 2: Request data and where the upstream gets it

| # | Field | Where | Rules | Category | Where the portal gets it |
|---|---|---|---|---|---|
| 1 | `orderId` | path | | Upstream, checked against DB | URL in the UI |
| 2 | `customerId` | body | `@NotNull` | Upstream, checked against DB | Logged-in session (`X-Customer-Id` header) |
| 3 | `reason` | body | `@NotBlank`, max 200 | Upstream | Typed by the customer in the UI |

`reason` is required but **never affects a flow and isn't stored**. A good tool should notice that
it only needs to be a valid non-blank string.

### Task 3: Data T5 pulls from its database

| Table.column | Used for | Flows |
|---|---|---|
| `ORDERS` (row exists) | Order must exist | N1 |
| `ORDERS.CUSTOMER_ID` | Must equal `customerId` | N2 |
| `ORDERS.STATUS` | `SHIPPED` or `CANCELLED` can't be cancelled | N3, N4 |
| `ORDERS.PAYMENT_METHOD`, `ORDERS.PAYMENT_REFERENCE` | Refund only for CARD orders with a reference | P1 vs P2 |

Also read: `ORDERS.TOTAL` (refund amount) and `ORDER_ITEM.PRODUCT_ID` / `QUANTITY` (to restore stock).

**Downstream:** `payment-service POST /payments/refund` (P1 only).
**Writes:** `ORDERS.STATUS = CANCELLED`; adds quantities back to `PRODUCT.STOCK`.

### Flows

| ID | Type | What makes it happen | Request | Response |
|---|---|---|---|---|
| O3-P1 | Positive | PLACED card order owned by the customer → refund | `5001`, `{"customerId":1001,"reason":"..."}` | 200, refund called |
| O3-P2 | Positive | PLACED invoice order → no refund | `5002`, `{"customerId":1003,"reason":"..."}` | 200, no refund |
| O3-N1 | Negative | No such order | `9999` | 404 `ORDER_NOT_FOUND` |
| O3-N2 | Negative | Order belongs to someone else | `5001`, `customerId 1002` | 403 `NOT_ORDER_OWNER` |
| O3-N3 | Negative | Order already shipped | `5003`, `customerId 1001` | 409 `ORDER_ALREADY_SHIPPED` |
| O3-N4 | Negative | Order already cancelled | `5004`, `customerId 1002` | 409 `ORDER_ALREADY_CANCELLED` |
| O3-V1 | Validation | `reason` missing | `5001`, `{"customerId":1001}` | 400 `VALIDATION_ERROR` |

---

## Where a tool would find each fact

| Fact | File | What to look for |
|---|---|---|
| Endpoints | `order-service/.../web/OrderController.java` | `@PostMapping`, `@GetMapping`, `@PutMapping` |
| Upstream of each endpoint | `cart-service` and `customer-portal-service` `client/OrderClient.java` | `@FeignClient(name = "order-service")` + the mapped path |
| Payload fields and rules | `order-service/.../dto/*Request.java` | Record fields and validation annotations |
| Database lookups | `order-service/.../service/OrderService.java` | `customerRepository.findById`, `productRepository.findById`, `couponRepository.findById`, `orderRepository.findById` |
| Branch conditions (flows) | `OrderService.java` | Every `if` / `orElseThrow` / `filter` that throws |
| Responses | `order-service/.../exception/*.java` | HTTP status and error code in each exception |
| Columns behind each condition | `order-service/.../domain/*.java` + `db/schema.sql` | `@Column` names on the fields used in conditions |
| Downstream | `order-service/.../client/PaymentClient.java` | `@FeignClient(name = "payment-service")` |
| Config thresholds | `order-service/src/main/resources/application.yml` | `orders.*` values injected with `@Value` |
| Upstream's own sources | `cart-service/.../service/CheckoutService.java` | Comments on each field of the built payload |

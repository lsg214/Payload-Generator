# Mock setup for the payload generator

A small, runnable set of Spring Boot services for developing and testing the payload generator.
**order-service is T5, the repository under analysis.** The other services exist so it has a
real upstream and downstream.

```
UI ──> cart-service (T4) ───────────┐
                                    ├──> order-service (T5) ──> payment-service (T6)
UI ──> customer-portal-service (T4) ┘
```

| Service | Role | Port | Database |
|---|---|---|---|
| `order-service` | T5, the repo to analyze | 8083 | `order_db`: CUSTOMER, PRODUCT, COUPON, ORDERS, ORDER_ITEM |
| `cart-service` | Upstream (T4) of `POST /orders` | 8081 | `cart_db`: CART, CART_ITEM |
| `customer-portal-service` | Upstream (T4) of `GET /orders/{id}` and `PUT /orders/{id}/cancel` | 8082 | none |
| `payment-service` | Downstream stub (charge/refund) | 8084 | none |

## What's in here

- **`ANSWER_KEY.md`**: the expected output for the tool. For every order-service endpoint: its
  upstream service, where each payload field comes from (upstream vs. database), every business
  flow (positive and negative), and a payload that triggers each flow.
- **`service-map.yaml`**: who calls whom, with the file that proves each link.
- **`order-service/src/test/.../OrderFlowsTest.java`**: one automated test per flow in the answer
  key (test names start with the flow ID, e.g. `O1_N7_...`). Uses an in-memory H2 database and a
  mocked payment-service, so it needs no MySQL.

## Run the tests (no MySQL needed)

Requires Java 17+ and Maven.

```bash
mvn clean verify
```

## Run everything for real

```bash
docker compose up -d                       # MySQL on localhost:3306 (root / example)
cd payment-service && mvn spring-boot:run  # then, in separate terminals:
cd order-service && mvn spring-boot:run
cd cart-service && mvn spring-boot:run
cd customer-portal-service && mvn spring-boot:run
```

Each service with a database **drops and reloads its sample data on start-up**, so restarting
returns everything to the state described in the answer key.

Example calls:

```bash
# Through the upstream (cart-service builds the payload from its cart tables)
curl -X POST localhost:8081/carts/CART-1/checkout -H 'Content-Type: application/json' \
  -d '{"shippingAddress":"1 Main St, Austin, TX","paymentMethod":"CARD"}'

# Directly against T5 with a hand-built payload
curl -X POST localhost:8083/orders -H 'Content-Type: application/json' \
  -d '{"cartId":"CART-X","customerId":1002,"orderType":"STANDARD","items":[{"productId":"PROD100","quantity":2}],"shippingAddress":"5 Oak Ave, Houston, TX","paymentMethod":"CARD"}'

# Through the portal (customer ID comes from the session header)
curl localhost:8082/my/orders/5001 -H 'X-Customer-Id: 1001'
curl -X POST localhost:8082/my/orders/5001/cancel -H 'X-Customer-Id: 1001' \
  -H 'Content-Type: application/json' -d '{"reason":"Changed my mind"}'
```

"""Checks the analyzer against ANSWER_KEY.md of the mock setup.

Run from the payload-analyzer folder:  python -m pytest -q
"""
from pathlib import Path

import pytest

from analyzer.analyze import analyze

MOCK = Path(__file__).resolve().parents[2] / "mock-setup"


@pytest.fixture(scope="module")
def result():
    if not MOCK.exists():
        pytest.skip(f"mock setup not found at {MOCK}")
    others = [MOCK / s for s in ("cart-service", "customer-portal-service", "payment-service")]
    return analyze(MOCK / "order-service", others)


def endpoint(result, eid):
    return next(e for e in result["endpoints"] if e["endpoint"] == eid)


def field(ep, key):
    return next(f for f in ep["fields"] if f["input"] == key)


def origin(ep, key):
    o = field(ep, key)["from_upstream"]
    assert len(o) == 1, o
    return o[0]


def test_finds_all_endpoints(result):
    assert {e["endpoint"] for e in result["endpoints"]} == {
        "POST /orders", "GET /orders/{orderId}", "PUT /orders/{orderId}/cancel"}


# ---------------------------------------------------------------- Task 1
@pytest.mark.parametrize("eid, upstream, caller", [
    ("POST /orders", "cart-service", "POST /carts/{cartId}/checkout"),
    ("GET /orders/{orderId}", "customer-portal-service", "GET /my/orders/{orderId}"),
    ("PUT /orders/{orderId}/cancel", "customer-portal-service", "POST /my/orders/{orderId}/cancel"),
])
def test_task1_upstream_service(result, eid, upstream, caller):
    ups = endpoint(result, eid)["upstream"]
    assert [(u["service"], u["called_from"]) for u in ups] == [(upstream, caller)]


# ---------------------------------------------------------------- Task 2
def test_task2_post_orders_field_origins(result):
    ep = endpoint(result, "POST /orders")
    assert {f["input"] for f in ep["fields"]} == {
        "body:cartId", "body:customerId", "body:orderType", "body:items[].productId",
        "body:items[].quantity", "body:shippingAddress", "body:couponCode", "body:paymentMethod"}

    assert origin(ep, "body:customerId")["category"] == "Upstream database"
    assert "cart_db.CART.CUSTOMER_ID" in origin(ep, "body:customerId")["sources"]
    assert "cart_db.CART.CART_ID" in origin(ep, "body:cartId")["sources"]
    assert origin(ep, "body:items[].productId")["sources"] == ["cart_db.CART_ITEM.PRODUCT_ID"]
    assert origin(ep, "body:items[].quantity")["sources"] == ["cart_db.CART_ITEM.QUANTITY"]

    order_type = origin(ep, "body:orderType")
    assert order_type["category"] == "Computed by upstream"
    assert set(order_type["sources"]) == {"config cart.bulk-threshold = 50", "cart_db.CART_ITEM.QUANTITY"}

    for key in ("body:shippingAddress", "body:couponCode", "body:paymentMethod"):
        assert origin(ep, key)["category"] == "UI input passed through"


def test_task2_portal_fields(result):
    get = endpoint(result, "GET /orders/{orderId}")
    assert origin(get, "path:orderId")["category"] == "UI input passed through"
    assert origin(get, "query:customerId")["category"] == "Request header (caller/session)"
    assert "X-Customer-Id" in origin(get, "query:customerId")["sources"][0]

    cancel = endpoint(result, "PUT /orders/{orderId}/cancel")
    assert origin(cancel, "body:customerId")["category"] == "Request header (caller/session)"
    assert origin(cancel, "body:reason")["category"] == "UI input passed through"


# ---------------------------------------------------------------- Task 3
def test_task3_post_orders_database(result):
    ep = endpoint(result, "POST /orders")
    s = ep["summary"]
    assert s["fields_checked_against_db"] == 4
    assert set(s["db_columns_deciding_branches"]) == {
        "CUSTOMER.STATUS", "CUSTOMER.TIER", "CUSTOMER.CREDIT_LIMIT",
        "PRODUCT.ACTIVE", "PRODUCT.STOCK", "PRODUCT.PRICE",
        "COUPON.ACTIVE", "COUPON.EXPIRES_ON", "COUPON.DISCOUNT_PERCENT"}
    assert s["tables_looked_up"] == ["COUPON", "CUSTOMER", "PRODUCT"]
    assert field(ep, "body:customerId")["t5_usage"]["looked_up_in"] == ["CUSTOMER (by CUSTOMER_ID)"]
    assert field(ep, "body:items[].productId")["t5_usage"]["looked_up_in"] == ["PRODUCT (by PRODUCT_ID)"]
    assert field(ep, "body:couponCode")["t5_usage"]["looked_up_in"] == ["COUPON (by CODE)"]
    assert field(ep, "body:items[].quantity")["t5_usage"]["compared_with_db"] == ["PRODUCT.STOCK"]
    assert {c["key"] for c in ep["config"]} == {"orders.bulk.min-quantity", "orders.premium.discount-percent"}
    assert [(d["service"], d["endpoint"]) for d in ep["downstream"]] == [("payment-service", "POST /payments/charge")]
    assert ep["downstream"][0]["response_decides_branch"]


def test_task3_get_and_cancel_database(result):
    get = endpoint(result, "GET /orders/{orderId}")
    assert get["summary"]["db_columns_deciding_branches"] == ["ORDERS.CUSTOMER_ID"]
    assert get["summary"]["fields_checked_against_db"] == 2

    cancel = endpoint(result, "PUT /orders/{orderId}/cancel")
    assert set(cancel["summary"]["db_columns_deciding_branches"]) == {
        "ORDERS.CUSTOMER_ID", "ORDERS.STATUS", "ORDERS.PAYMENT_METHOD", "ORDERS.PAYMENT_REFERENCE"}
    assert cancel["summary"]["fields_checked_against_db"] == 2
    assert cancel["summary"]["fields_not_used_by_logic"] == ["body:reason"]
    assert [(d["service"], d["endpoint"]) for d in cancel["downstream"]] == [("payment-service", "POST /payments/refund")]

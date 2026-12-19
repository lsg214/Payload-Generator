package com.example.cartservice.client;

import java.util.List;

/**
 * cart-service's copy of order-service's POST /orders payload.
 * Where each field comes from is documented in CheckoutService.
 */
public record CreateOrderRequest(
        String cartId,
        Long customerId,
        String orderType,
        List<OrderItemRequest> items,
        String shippingAddress,
        String couponCode,
        String paymentMethod
) {
    public record OrderItemRequest(String productId, Integer quantity) {
    }
}

package com.example.cartservice.web;

import jakarta.validation.constraints.NotBlank;

/**
 * What the UI sends to cart-service when the shopper clicks "Place order".
 */
public record CheckoutRequest(
        @NotBlank String shippingAddress,
        String couponCode,
        @NotBlank String paymentMethod
) {
}

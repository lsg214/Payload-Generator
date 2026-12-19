package com.example.orderservice.dto;

import com.example.orderservice.domain.OrderType;
import com.example.orderservice.domain.PaymentMethod;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

import java.util.List;

/**
 * Payload for POST /orders. Sent by the upstream cart-service.
 */
public record CreateOrderRequest(
        @NotBlank @Size(max = 40) String cartId,
        @NotNull Long customerId,
        @NotNull OrderType orderType,
        @NotEmpty @Valid List<OrderItemRequest> items,
        @NotBlank @Size(max = 255) String shippingAddress,
        @Size(max = 30) String couponCode,
        @NotNull PaymentMethod paymentMethod
) {
}

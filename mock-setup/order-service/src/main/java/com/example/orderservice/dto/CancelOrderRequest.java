package com.example.orderservice.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

/**
 * Payload for PUT /orders/{orderId}/cancel. Sent by the upstream customer-portal-service.
 */
public record CancelOrderRequest(
        @NotNull Long customerId,
        @NotBlank @Size(max = 200) String reason
) {
}

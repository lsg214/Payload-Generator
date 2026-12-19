package com.example.orderservice.client;

import java.math.BigDecimal;

public record ChargeRequest(
        Long customerId,
        String cartId,
        BigDecimal amount
) {
}

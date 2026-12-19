package com.example.orderservice.client;

import java.math.BigDecimal;

public record RefundRequest(
        String paymentReference,
        BigDecimal amount
) {
}

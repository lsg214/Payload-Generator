package com.example.orderservice.client;

public record ChargeResponse(
        String status,
        String paymentReference
) {
    public boolean isApproved() {
        return "APPROVED".equals(status);
    }
}

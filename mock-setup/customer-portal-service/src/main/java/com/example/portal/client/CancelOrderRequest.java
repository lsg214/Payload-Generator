package com.example.portal.client;

/**
 * customer-portal-service's copy of order-service's cancel payload.
 */
public record CancelOrderRequest(
        Long customerId,   // from the logged-in session (X-Customer-Id header)
        String reason      // typed by the customer in the UI
) {
}

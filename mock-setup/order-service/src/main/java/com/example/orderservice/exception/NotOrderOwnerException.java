package com.example.orderservice.exception;

import org.springframework.http.HttpStatus;

public class NotOrderOwnerException extends BusinessException {
    public NotOrderOwnerException(Long orderId, Long customerId) {
        super(HttpStatus.FORBIDDEN, "NOT_ORDER_OWNER",
                "Order " + orderId + " does not belong to customer " + customerId);
    }
}

package com.example.orderservice.exception;

import org.springframework.http.HttpStatus;

public class PaymentMethodNotAllowedException extends BusinessException {
    public PaymentMethodNotAllowedException(String paymentMethod, String tier) {
        super(HttpStatus.UNPROCESSABLE_ENTITY, "PAYMENT_METHOD_NOT_ALLOWED",
                paymentMethod + " is not allowed for " + tier + " customers");
    }
}

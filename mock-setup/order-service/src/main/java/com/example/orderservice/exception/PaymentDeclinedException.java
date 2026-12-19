package com.example.orderservice.exception;

import org.springframework.http.HttpStatus;

public class PaymentDeclinedException extends BusinessException {
    public PaymentDeclinedException() {
        super(HttpStatus.PAYMENT_REQUIRED, "PAYMENT_DECLINED", "The payment service declined the charge");
    }
}

package com.example.orderservice.exception;

import org.springframework.http.HttpStatus;

public class OrderNotCancellableException extends BusinessException {
    public OrderNotCancellableException(String code, String message) {
        super(HttpStatus.CONFLICT, code, message);
    }
}

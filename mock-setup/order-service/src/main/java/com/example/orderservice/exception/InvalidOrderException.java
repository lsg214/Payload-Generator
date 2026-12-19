package com.example.orderservice.exception;

import org.springframework.http.HttpStatus;

public class InvalidOrderException extends BusinessException {
    public InvalidOrderException(String code, String message) {
        super(HttpStatus.UNPROCESSABLE_ENTITY, code, message);
    }
}

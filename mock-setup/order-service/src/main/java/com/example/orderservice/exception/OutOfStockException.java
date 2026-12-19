package com.example.orderservice.exception;

import org.springframework.http.HttpStatus;

public class OutOfStockException extends BusinessException {
    public OutOfStockException(String productId, int requested, int available) {
        super(HttpStatus.CONFLICT, "OUT_OF_STOCK",
                "Product " + productId + ": requested " + requested + ", available " + available);
    }
}

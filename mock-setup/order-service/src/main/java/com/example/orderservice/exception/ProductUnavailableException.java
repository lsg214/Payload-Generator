package com.example.orderservice.exception;

import org.springframework.http.HttpStatus;

public class ProductUnavailableException extends BusinessException {
    public ProductUnavailableException(String productId) {
        super(HttpStatus.UNPROCESSABLE_ENTITY, "PRODUCT_UNAVAILABLE",
                "Product " + productId + " is no longer sold");
    }
}

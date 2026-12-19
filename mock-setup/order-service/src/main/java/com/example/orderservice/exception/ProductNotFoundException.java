package com.example.orderservice.exception;

import org.springframework.http.HttpStatus;

public class ProductNotFoundException extends BusinessException {
    public ProductNotFoundException(String productId) {
        super(HttpStatus.NOT_FOUND, "PRODUCT_NOT_FOUND", "Product " + productId + " does not exist");
    }
}

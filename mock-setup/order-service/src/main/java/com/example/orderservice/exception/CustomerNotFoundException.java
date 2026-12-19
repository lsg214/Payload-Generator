package com.example.orderservice.exception;

import org.springframework.http.HttpStatus;

public class CustomerNotFoundException extends BusinessException {
    public CustomerNotFoundException(Long customerId) {
        super(HttpStatus.NOT_FOUND, "CUSTOMER_NOT_FOUND", "Customer " + customerId + " does not exist");
    }
}

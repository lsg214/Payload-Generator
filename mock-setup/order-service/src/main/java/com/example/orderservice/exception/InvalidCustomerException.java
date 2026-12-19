package com.example.orderservice.exception;

import org.springframework.http.HttpStatus;

public class InvalidCustomerException extends BusinessException {
    public InvalidCustomerException(Long customerId, String status) {
        super(HttpStatus.UNPROCESSABLE_ENTITY, "CUSTOMER_NOT_ACTIVE",
                "Customer " + customerId + " is " + status + " and cannot place orders");
    }
}

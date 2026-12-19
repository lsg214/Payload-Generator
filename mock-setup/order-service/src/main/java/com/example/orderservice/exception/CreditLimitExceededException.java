package com.example.orderservice.exception;

import org.springframework.http.HttpStatus;

import java.math.BigDecimal;

public class CreditLimitExceededException extends BusinessException {
    public CreditLimitExceededException(BigDecimal total, BigDecimal creditLimit) {
        super(HttpStatus.UNPROCESSABLE_ENTITY, "CREDIT_LIMIT_EXCEEDED",
                "Order total " + total + " exceeds credit limit " + creditLimit);
    }
}

package com.example.orderservice.exception;

import org.springframework.http.HttpStatus;

public class InvalidCouponException extends BusinessException {
    public InvalidCouponException(String couponCode) {
        super(HttpStatus.UNPROCESSABLE_ENTITY, "INVALID_COUPON",
                "Coupon " + couponCode + " does not exist, is inactive or has expired");
    }
}

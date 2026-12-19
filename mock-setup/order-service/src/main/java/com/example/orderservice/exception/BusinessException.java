package com.example.orderservice.exception;

import org.springframework.http.HttpStatus;

/**
 * Base class for every business-rule failure. Each subclass maps to one negative flow
 * and carries the HTTP status and error code returned to the caller.
 */
public abstract class BusinessException extends RuntimeException {

    private final HttpStatus status;
    private final String code;

    protected BusinessException(HttpStatus status, String code, String message) {
        super(message);
        this.status = status;
        this.code = code;
    }

    public HttpStatus getStatus() {
        return status;
    }

    public String getCode() {
        return code;
    }
}

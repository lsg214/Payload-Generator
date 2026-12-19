package com.example.portal;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.cloud.openfeign.EnableFeignClients;

/**
 * Customer portal. Upstream of order-service for GET /orders/{orderId} and
 * PUT /orders/{orderId}/cancel. Has no database: the customer ID comes from the
 * logged-in session (simulated with the X-Customer-Id header).
 */
@SpringBootApplication
@EnableFeignClients
public class CustomerPortalApplication {
    public static void main(String[] args) {
        SpringApplication.run(CustomerPortalApplication.class, args);
    }
}

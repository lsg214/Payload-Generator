package com.example.orderservice;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.cloud.openfeign.EnableFeignClients;

/**
 * T5 - Order service. This is the repository the payload generator analyzes.
 * Upstream callers: cart-service (POST /orders), customer-portal-service (GET, cancel).
 * Downstream calls: payment-service (charge, refund).
 */
@SpringBootApplication
@EnableFeignClients
public class OrderServiceApplication {
    public static void main(String[] args) {
        SpringApplication.run(OrderServiceApplication.class, args);
    }
}

package com.example.cartservice;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.cloud.openfeign.EnableFeignClients;

/**
 * T4 - Cart service. Upstream of order-service: at checkout it builds the
 * POST /orders payload from its own cart tables plus the checkout form, then calls order-service.
 */
@SpringBootApplication
@EnableFeignClients
public class CartServiceApplication {
    public static void main(String[] args) {
        SpringApplication.run(CartServiceApplication.class, args);
    }
}

package com.example.cartservice.client;

import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;

import java.util.Map;

/**
 * Calls T5 (order-service). This client is how a tool can tell that
 * cart-service is the upstream caller of POST /orders.
 */
@FeignClient(name = "order-service", url = "${clients.order.url}")
public interface OrderClient {

    @PostMapping("/orders")
    Map<String, Object> placeOrder(@RequestBody CreateOrderRequest request);
}

package com.example.portal.client;

import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestParam;

import java.util.Map;

/**
 * Calls T5 (order-service). This client is how a tool can tell that
 * customer-portal-service is the upstream caller of the GET and cancel endpoints.
 */
@FeignClient(name = "order-service", url = "${clients.order.url}")
public interface OrderClient {

    @GetMapping("/orders/{orderId}")
    Map<String, Object> getOrder(@PathVariable("orderId") Long orderId,
                                 @RequestParam("customerId") Long customerId);

    @PutMapping("/orders/{orderId}/cancel")
    Map<String, Object> cancelOrder(@PathVariable("orderId") Long orderId,
                                    @RequestBody CancelOrderRequest request);
}

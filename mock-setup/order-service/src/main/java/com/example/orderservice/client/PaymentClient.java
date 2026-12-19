package com.example.orderservice.client;

import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;

/**
 * Downstream dependency: payment-service.
 */
@FeignClient(name = "payment-service", url = "${clients.payment.url}")
public interface PaymentClient {

    @PostMapping("/payments/charge")
    ChargeResponse charge(@RequestBody ChargeRequest request);

    @PostMapping("/payments/refund")
    RefundResponse refund(@RequestBody RefundRequest request);
}

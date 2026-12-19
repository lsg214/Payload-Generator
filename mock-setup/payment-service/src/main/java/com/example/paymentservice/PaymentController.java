package com.example.paymentservice;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.math.BigDecimal;
import java.util.Map;
import java.util.concurrent.atomic.AtomicLong;

@RestController
@RequestMapping("/payments")
public class PaymentController {

    private final AtomicLong sequence = new AtomicLong(10000);
    private final BigDecimal declineAbove;

    public PaymentController(@Value("${payments.decline-above}") BigDecimal declineAbove) {
        this.declineAbove = declineAbove;
    }

    public record ChargeRequest(Long customerId, String cartId, BigDecimal amount) {
    }

    public record RefundRequest(String paymentReference, BigDecimal amount) {
    }

    @PostMapping("/charge")
    public Map<String, Object> charge(@RequestBody ChargeRequest request) {
        if (request.amount().compareTo(declineAbove) > 0) {
            return Map.of("status", "DECLINED");
        }
        return Map.of("status", "APPROVED", "paymentReference", "PAY-" + sequence.incrementAndGet());
    }

    @PostMapping("/refund")
    public Map<String, Object> refund(@RequestBody RefundRequest request) {
        return Map.of("status", "REFUNDED");
    }
}

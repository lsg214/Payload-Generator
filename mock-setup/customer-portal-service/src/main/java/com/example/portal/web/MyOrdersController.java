package com.example.portal.web;

import com.example.portal.client.CancelOrderRequest;
import com.example.portal.client.OrderClient;
import feign.FeignException;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RestController;

import java.util.Map;

@RestController
public class MyOrdersController {

    private final OrderClient orderClient;

    public MyOrdersController(OrderClient orderClient) {
        this.orderClient = orderClient;
    }

    @GetMapping("/my/orders/{orderId}")
    public Map<String, Object> viewOrder(@RequestHeader("X-Customer-Id") Long customerId,
                                         @PathVariable Long orderId) {
        return orderClient.getOrder(orderId, customerId);
    }

    @PostMapping("/my/orders/{orderId}/cancel")
    public Map<String, Object> cancelOrder(@RequestHeader("X-Customer-Id") Long customerId,
                                           @PathVariable Long orderId,
                                           @Valid @RequestBody CancelForm form) {
        return orderClient.cancelOrder(orderId, new CancelOrderRequest(customerId, form.reason()));
    }

    /** What the UI sends when the customer clicks "Cancel order". */
    public record CancelForm(@NotBlank String reason) {
    }

    /** Pass order-service errors (status and body) straight back to the caller. */
    @ExceptionHandler(FeignException.class)
    public ResponseEntity<String> orderServiceError(FeignException ex) {
        int status = ex.status() > 0 ? ex.status() : HttpStatus.BAD_GATEWAY.value();
        return ResponseEntity.status(status).contentType(MediaType.APPLICATION_JSON).body(ex.contentUTF8());
    }
}

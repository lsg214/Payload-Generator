package com.example.cartservice.web;

import com.example.cartservice.service.CheckoutService;
import feign.FeignException;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

import java.util.Map;

@RestController
public class CheckoutController {

    private final CheckoutService checkoutService;

    public CheckoutController(CheckoutService checkoutService) {
        this.checkoutService = checkoutService;
    }

    @PostMapping("/carts/{cartId}/checkout")
    @ResponseStatus(HttpStatus.CREATED)
    public Map<String, Object> checkout(@PathVariable String cartId, @Valid @RequestBody CheckoutRequest request) {
        return checkoutService.checkout(cartId, request);
    }

    /** Pass order-service errors (status and body) straight back to the caller. */
    @ExceptionHandler(FeignException.class)
    public ResponseEntity<String> orderServiceError(FeignException ex) {
        int status = ex.status() > 0 ? ex.status() : HttpStatus.BAD_GATEWAY.value();
        return ResponseEntity.status(status).contentType(MediaType.APPLICATION_JSON).body(ex.contentUTF8());
    }
}

package com.example.cartservice.service;

import com.example.cartservice.client.CreateOrderRequest;
import com.example.cartservice.client.OrderClient;
import com.example.cartservice.domain.Cart;
import com.example.cartservice.domain.CartStatus;
import com.example.cartservice.repository.CartRepository;
import com.example.cartservice.web.CheckoutRequest;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;

import java.util.List;
import java.util.Map;

@Service
public class CheckoutService {

    private final CartRepository cartRepository;
    private final OrderClient orderClient;
    private final int bulkThreshold;

    public CheckoutService(CartRepository cartRepository, OrderClient orderClient,
                           @Value("${cart.bulk-threshold}") int bulkThreshold) {
        this.cartRepository = cartRepository;
        this.orderClient = orderClient;
        this.bulkThreshold = bulkThreshold;
    }

    @Transactional
    public Map<String, Object> checkout(String cartId, CheckoutRequest checkout) {
        Cart cart = cartRepository.findById(cartId)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Cart " + cartId + " not found"));

        if (cart.getStatus() != CartStatus.OPEN) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "Cart " + cartId + " is already checked out");
        }

        List<CreateOrderRequest.OrderItemRequest> items = cart.getItems().stream()
                .map(i -> new CreateOrderRequest.OrderItemRequest(i.getProductId(), i.getQuantity()))
                .toList();

        String orderType = cart.totalQuantity() >= bulkThreshold ? "BULK" : "STANDARD";

        CreateOrderRequest payload = new CreateOrderRequest(
                cart.getId(),                    // cart_db.CART.CART_ID
                cart.getCustomerId(),            // cart_db.CART.CUSTOMER_ID
                orderType,                       // computed here from cart_db.CART_ITEM.QUANTITY
                items,                           // cart_db.CART_ITEM.PRODUCT_ID / QUANTITY
                checkout.shippingAddress(),      // UI checkout form
                checkout.couponCode(),           // UI checkout form (optional)
                checkout.paymentMethod());       // UI checkout form

        Map<String, Object> order = orderClient.placeOrder(payload);
        cart.markCheckedOut();
        return order;
    }
}

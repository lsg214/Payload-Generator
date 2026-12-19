package com.example.orderservice.dto;

import com.example.orderservice.domain.Order;
import com.example.orderservice.domain.OrderStatus;
import com.example.orderservice.domain.OrderType;
import com.example.orderservice.domain.PaymentMethod;

import java.math.BigDecimal;
import java.time.LocalDateTime;
import java.util.List;

public record OrderResponse(
        Long orderId,
        Long customerId,
        String cartId,
        OrderType orderType,
        OrderStatus status,
        PaymentMethod paymentMethod,
        String paymentReference,
        String shippingAddress,
        String couponCode,
        BigDecimal subtotal,
        BigDecimal discount,
        BigDecimal total,
        LocalDateTime createdAt,
        List<OrderItemResponse> items
) {
    public static OrderResponse from(Order order) {
        List<OrderItemResponse> items = order.getItems().stream()
                .map(i -> new OrderItemResponse(
                        i.getProduct().getId(), i.getProduct().getName(), i.getQuantity(), i.getUnitPrice()))
                .toList();
        return new OrderResponse(
                order.getId(),
                order.getCustomer().getId(),
                order.getCartId(),
                order.getOrderType(),
                order.getStatus(),
                order.getPaymentMethod(),
                order.getPaymentReference(),
                order.getShippingAddress(),
                order.getCouponCode(),
                order.getSubtotal(),
                order.getDiscount(),
                order.getTotal(),
                order.getCreatedAt(),
                items);
    }
}

package com.example.orderservice.service;

import com.example.orderservice.client.ChargeRequest;
import com.example.orderservice.client.ChargeResponse;
import com.example.orderservice.client.PaymentClient;
import com.example.orderservice.client.RefundRequest;
import com.example.orderservice.domain.Coupon;
import com.example.orderservice.domain.Customer;
import com.example.orderservice.domain.CustomerTier;
import com.example.orderservice.domain.Order;
import com.example.orderservice.domain.OrderItem;
import com.example.orderservice.domain.OrderStatus;
import com.example.orderservice.domain.OrderType;
import com.example.orderservice.domain.PaymentMethod;
import com.example.orderservice.domain.Product;
import com.example.orderservice.dto.CancelOrderRequest;
import com.example.orderservice.dto.CreateOrderRequest;
import com.example.orderservice.dto.OrderItemRequest;
import com.example.orderservice.dto.OrderResponse;
import com.example.orderservice.exception.CreditLimitExceededException;
import com.example.orderservice.exception.CustomerNotFoundException;
import com.example.orderservice.exception.InvalidCouponException;
import com.example.orderservice.exception.InvalidCustomerException;
import com.example.orderservice.exception.InvalidOrderException;
import com.example.orderservice.exception.NotOrderOwnerException;
import com.example.orderservice.exception.OrderNotCancellableException;
import com.example.orderservice.exception.OrderNotFoundException;
import com.example.orderservice.exception.OutOfStockException;
import com.example.orderservice.exception.PaymentDeclinedException;
import com.example.orderservice.exception.PaymentMethodNotAllowedException;
import com.example.orderservice.exception.ProductNotFoundException;
import com.example.orderservice.exception.ProductUnavailableException;
import com.example.orderservice.repository.CouponRepository;
import com.example.orderservice.repository.CustomerRepository;
import com.example.orderservice.repository.OrderRepository;
import com.example.orderservice.repository.ProductRepository;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;

@Service
public class OrderService {

    private final CustomerRepository customerRepository;
    private final ProductRepository productRepository;
    private final CouponRepository couponRepository;
    private final OrderRepository orderRepository;
    private final PaymentClient paymentClient;
    private final int bulkMinQuantity;
    private final int premiumDiscountPercent;

    public OrderService(CustomerRepository customerRepository,
                        ProductRepository productRepository,
                        CouponRepository couponRepository,
                        OrderRepository orderRepository,
                        PaymentClient paymentClient,
                        @Value("${orders.bulk.min-quantity}") int bulkMinQuantity,
                        @Value("${orders.premium.discount-percent}") int premiumDiscountPercent) {
        this.customerRepository = customerRepository;
        this.productRepository = productRepository;
        this.couponRepository = couponRepository;
        this.orderRepository = orderRepository;
        this.paymentClient = paymentClient;
        this.bulkMinQuantity = bulkMinQuantity;
        this.premiumDiscountPercent = premiumDiscountPercent;
    }

    // ---------------------------------------------------------------------
    // POST /orders
    // ---------------------------------------------------------------------
    @Transactional
    public OrderResponse createOrder(CreateOrderRequest request) {

        // 1. Customer must exist and be ACTIVE
        Customer customer = customerRepository.findById(request.customerId())
                .orElseThrow(() -> new CustomerNotFoundException(request.customerId()));

        if (!customer.isActive()) {
            throw new InvalidCustomerException(customer.getId(), customer.getStatus().name());
        }

        // 2. Bulk orders: CORPORATE customers only, and a minimum total quantity
        int totalQuantity = request.items().stream().mapToInt(OrderItemRequest::quantity).sum();

        if (request.orderType() == OrderType.BULK) {
            if (customer.getTier() != CustomerTier.CORPORATE) {
                throw new InvalidOrderException("BULK_REQUIRES_CORPORATE",
                        "Bulk orders are only available to CORPORATE customers");
            }
            if (totalQuantity < bulkMinQuantity) {
                throw new InvalidOrderException("BULK_MIN_QUANTITY",
                        "Bulk orders need at least " + bulkMinQuantity + " units, got " + totalQuantity);
            }
        }

        // 3. Every product must exist, be sold, and be in stock
        List<Product> products = new ArrayList<>();
        for (OrderItemRequest item : request.items()) {
            Product product = productRepository.findById(item.productId())
                    .orElseThrow(() -> new ProductNotFoundException(item.productId()));

            if (!product.isActive()) {
                throw new ProductUnavailableException(product.getId());
            }
            if (product.getStock() < item.quantity()) {
                throw new OutOfStockException(product.getId(), item.quantity(), product.getStock());
            }
            products.add(product);
        }

        // 4. Pricing: subtotal from PRODUCT.PRICE, then coupon and tier discounts
        BigDecimal subtotal = BigDecimal.ZERO;
        for (int i = 0; i < products.size(); i++) {
            BigDecimal lineTotal = products.get(i).getPrice()
                    .multiply(BigDecimal.valueOf(request.items().get(i).quantity()));
            subtotal = subtotal.add(lineTotal);
        }

        BigDecimal discount = BigDecimal.ZERO;

        if (request.couponCode() != null && !request.couponCode().isBlank()) {
            Coupon coupon = couponRepository.findById(request.couponCode())
                    .filter(c -> c.isUsableOn(LocalDate.now()))
                    .orElseThrow(() -> new InvalidCouponException(request.couponCode()));
            discount = discount.add(percentOf(subtotal, coupon.getDiscountPercent()));
        }

        if (customer.getTier() == CustomerTier.PREMIUM) {
            discount = discount.add(percentOf(subtotal, premiumDiscountPercent));
        }

        subtotal = subtotal.setScale(2, RoundingMode.HALF_UP);
        discount = discount.setScale(2, RoundingMode.HALF_UP);
        BigDecimal total = subtotal.subtract(discount);

        // 5. Payment: INVOICE is CORPORATE-only and limited by credit; CARD goes to payment-service
        String paymentReference = null;

        if (request.paymentMethod() == PaymentMethod.INVOICE) {
            if (customer.getTier() != CustomerTier.CORPORATE) {
                throw new PaymentMethodNotAllowedException(request.paymentMethod().name(), customer.getTier().name());
            }
            if (total.compareTo(customer.getCreditLimit()) > 0) {
                throw new CreditLimitExceededException(total, customer.getCreditLimit());
            }
        } else {
            ChargeResponse charge = paymentClient.charge(
                    new ChargeRequest(customer.getId(), request.cartId(), total));
            if (!charge.isApproved()) {
                throw new PaymentDeclinedException();
            }
            paymentReference = charge.paymentReference();
        }

        // 6. Persist the order and reserve stock
        Order order = new Order(customer, request.cartId(), request.orderType(), request.paymentMethod(),
                request.shippingAddress(), request.couponCode());
        for (int i = 0; i < products.size(); i++) {
            Product product = products.get(i);
            int quantity = request.items().get(i).quantity();
            product.reduceStock(quantity);
            order.addItem(product, quantity);
        }
        order.applyPricing(subtotal, discount, total);
        order.markPaid(paymentReference);

        return OrderResponse.from(orderRepository.save(order));
    }

    // ---------------------------------------------------------------------
    // GET /orders/{orderId}?customerId=
    // ---------------------------------------------------------------------
    @Transactional(readOnly = true)
    public OrderResponse getOrder(Long orderId, Long customerId) {
        Order order = loadOwnedOrder(orderId, customerId);
        return OrderResponse.from(order);
    }

    // ---------------------------------------------------------------------
    // PUT /orders/{orderId}/cancel
    // ---------------------------------------------------------------------
    @Transactional
    public OrderResponse cancelOrder(Long orderId, CancelOrderRequest request) {
        Order order = loadOwnedOrder(orderId, request.customerId());

        if (order.getStatus() == OrderStatus.SHIPPED) {
            throw new OrderNotCancellableException("ORDER_ALREADY_SHIPPED",
                    "Order " + orderId + " has already shipped");
        }
        if (order.getStatus() == OrderStatus.CANCELLED) {
            throw new OrderNotCancellableException("ORDER_ALREADY_CANCELLED",
                    "Order " + orderId + " is already cancelled");
        }

        for (OrderItem item : order.getItems()) {
            item.getProduct().restoreStock(item.getQuantity());
        }

        if (order.getPaymentMethod() == PaymentMethod.CARD && order.getPaymentReference() != null) {
            paymentClient.refund(new RefundRequest(order.getPaymentReference(), order.getTotal()));
        }

        order.cancel();
        return OrderResponse.from(order);
    }

    private Order loadOwnedOrder(Long orderId, Long customerId) {
        Order order = orderRepository.findById(orderId)
                .orElseThrow(() -> new OrderNotFoundException(orderId));
        if (!order.belongsTo(customerId)) {
            throw new NotOrderOwnerException(orderId, customerId);
        }
        return order;
    }

    private static BigDecimal percentOf(BigDecimal amount, int percent) {
        return amount.multiply(BigDecimal.valueOf(percent)).divide(BigDecimal.valueOf(100), 2, RoundingMode.HALF_UP);
    }
}

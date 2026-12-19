package com.example.orderservice.domain;

import jakarta.persistence.CascadeType;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.FetchType;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.ManyToOne;
import jakarta.persistence.OneToMany;
import jakarta.persistence.Table;

import java.math.BigDecimal;
import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.List;

@Entity(name = "CustomerOrder")   // "Order" is a reserved word in JPQL
@Table(name = "ORDERS")
public class Order {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    @Column(name = "ORDER_ID")
    private Long id;

    @ManyToOne(fetch = FetchType.EAGER, optional = false)
    @JoinColumn(name = "CUSTOMER_ID", nullable = false)
    private Customer customer;

    @Column(name = "CART_ID", nullable = false)
    private String cartId;

    @Enumerated(EnumType.STRING)
    @Column(name = "ORDER_TYPE", nullable = false)
    private OrderType orderType;

    @Enumerated(EnumType.STRING)
    @Column(name = "STATUS", nullable = false)
    private OrderStatus status;

    @Enumerated(EnumType.STRING)
    @Column(name = "PAYMENT_METHOD", nullable = false)
    private PaymentMethod paymentMethod;

    @Column(name = "PAYMENT_REFERENCE")
    private String paymentReference;

    @Column(name = "SHIPPING_ADDRESS", nullable = false)
    private String shippingAddress;

    @Column(name = "COUPON_CODE")
    private String couponCode;

    @Column(name = "SUBTOTAL", nullable = false)
    private BigDecimal subtotal;

    @Column(name = "DISCOUNT", nullable = false)
    private BigDecimal discount;

    @Column(name = "TOTAL", nullable = false)
    private BigDecimal total;

    @Column(name = "CREATED_AT", nullable = false)
    private LocalDateTime createdAt;

    @OneToMany(mappedBy = "order", cascade = CascadeType.ALL, fetch = FetchType.EAGER)
    private List<OrderItem> items = new ArrayList<>();

    protected Order() {
    }

    public Order(Customer customer, String cartId, OrderType orderType, PaymentMethod paymentMethod,
                 String shippingAddress, String couponCode) {
        this.customer = customer;
        this.cartId = cartId;
        this.orderType = orderType;
        this.paymentMethod = paymentMethod;
        this.shippingAddress = shippingAddress;
        this.couponCode = couponCode;
        this.status = OrderStatus.PLACED;
        this.createdAt = LocalDateTime.now();
    }

    public void addItem(Product product, int quantity) {
        items.add(new OrderItem(this, product, quantity, product.getPrice()));
    }

    public void applyPricing(BigDecimal subtotal, BigDecimal discount, BigDecimal total) {
        this.subtotal = subtotal;
        this.discount = discount;
        this.total = total;
    }

    public void markPaid(String paymentReference) {
        this.paymentReference = paymentReference;
    }

    public void cancel() {
        this.status = OrderStatus.CANCELLED;
    }

    public boolean belongsTo(Long customerId) {
        return customer.getId().equals(customerId);
    }

    public Long getId() { return id; }
    public Customer getCustomer() { return customer; }
    public String getCartId() { return cartId; }
    public OrderType getOrderType() { return orderType; }
    public OrderStatus getStatus() { return status; }
    public PaymentMethod getPaymentMethod() { return paymentMethod; }
    public String getPaymentReference() { return paymentReference; }
    public String getShippingAddress() { return shippingAddress; }
    public String getCouponCode() { return couponCode; }
    public BigDecimal getSubtotal() { return subtotal; }
    public BigDecimal getDiscount() { return discount; }
    public BigDecimal getTotal() { return total; }
    public LocalDateTime getCreatedAt() { return createdAt; }
    public List<OrderItem> getItems() { return items; }
}

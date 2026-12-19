package com.example.orderservice.domain;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

import java.time.LocalDate;

@Entity
@Table(name = "COUPON")
public class Coupon {

    @Id
    @Column(name = "CODE")
    private String code;

    @Column(name = "DISCOUNT_PERCENT", nullable = false)
    private int discountPercent;

    @Column(name = "EXPIRES_ON", nullable = false)
    private LocalDate expiresOn;

    @Column(name = "ACTIVE", nullable = false)
    private boolean active;

    protected Coupon() {
    }

    public boolean isUsableOn(LocalDate date) {
        return active && !expiresOn.isBefore(date);
    }

    public String getCode() { return code; }
    public int getDiscountPercent() { return discountPercent; }
    public LocalDate getExpiresOn() { return expiresOn; }
    public boolean isActive() { return active; }
}

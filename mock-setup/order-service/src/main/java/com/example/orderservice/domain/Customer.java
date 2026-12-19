package com.example.orderservice.domain;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

import java.math.BigDecimal;

@Entity
@Table(name = "CUSTOMER")
public class Customer {

    @Id
    @Column(name = "CUSTOMER_ID")
    private Long id;

    @Column(name = "NAME", nullable = false)
    private String name;

    @Column(name = "EMAIL", nullable = false, unique = true)
    private String email;

    @Enumerated(EnumType.STRING)
    @Column(name = "STATUS", nullable = false)
    private CustomerStatus status;

    @Enumerated(EnumType.STRING)
    @Column(name = "TIER", nullable = false)
    private CustomerTier tier;

    @Column(name = "CREDIT_LIMIT", nullable = false)
    private BigDecimal creditLimit;

    protected Customer() {
    }

    public boolean isActive() {
        return status == CustomerStatus.ACTIVE;
    }

    public Long getId() { return id; }
    public String getName() { return name; }
    public String getEmail() { return email; }
    public CustomerStatus getStatus() { return status; }
    public CustomerTier getTier() { return tier; }
    public BigDecimal getCreditLimit() { return creditLimit; }
}

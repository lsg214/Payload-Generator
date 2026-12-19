package com.example.orderservice;

import com.example.orderservice.client.ChargeResponse;
import com.example.orderservice.client.PaymentClient;
import com.example.orderservice.client.RefundRequest;
import com.example.orderservice.client.RefundResponse;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.http.MediaType;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.jdbc.Sql;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;

import static org.hamcrest.Matchers.nullValue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.argThat;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * One test per flow in ANSWER_KEY.md. Test names start with the flow ID.
 * The database is reset to the sample data before every test.
 */
@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("test")
@Sql(scripts = {"classpath:db/schema.sql", "classpath:db/data.sql"})
class OrderFlowsTest {

    @Autowired
    private MockMvc mvc;

    @MockBean
    private PaymentClient paymentClient;

    @BeforeEach
    void approvePaymentsByDefault() {
        when(paymentClient.charge(any())).thenReturn(new ChargeResponse("APPROVED", "PAY-TEST"));
        when(paymentClient.refund(any())).thenReturn(new RefundResponse("REFUNDED"));
    }

    // ===================================================================
    // POST /orders  (upstream: cart-service)
    // ===================================================================

    @Test
    void O1_P1_standardCustomerPaysByCard() throws Exception {
        placeOrder(order(1001, "STANDARD", "PROD100", 2, null, "CARD"))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.status").value("PLACED"))
                .andExpect(jsonPath("$.subtotal").value(50.0))
                .andExpect(jsonPath("$.discount").value(0.0))
                .andExpect(jsonPath("$.total").value(50.0))
                .andExpect(jsonPath("$.paymentReference").value("PAY-TEST"));
    }

    @Test
    void O1_P2_premiumCustomerGetsTierDiscount() throws Exception {
        placeOrder(order(1002, "STANDARD", "PROD100", 2, null, "CARD"))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.discount").value(5.0))
                .andExpect(jsonPath("$.total").value(45.0));
    }

    @Test
    void O1_P3_validCouponApplied() throws Exception {
        placeOrder(order(1001, "STANDARD", "PROD200", 1, "SAVE10", "CARD"))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.subtotal").value(80.0))
                .andExpect(jsonPath("$.discount").value(8.0))
                .andExpect(jsonPath("$.total").value(72.0));
    }

    @Test
    void O1_P4_corporateBulkOrderOnInvoice() throws Exception {
        placeOrder(order(1003, "BULK", "PROD100", 60, null, "INVOICE"))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.orderType").value("BULK"))
                .andExpect(jsonPath("$.total").value(1500.0))
                .andExpect(jsonPath("$.paymentReference").value(nullValue()));
        verify(paymentClient, never()).charge(any());
    }

    @Test
    void O1_N1_customerDoesNotExist() throws Exception {
        placeOrder(order(9999, "STANDARD", "PROD100", 1, null, "CARD"))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("CUSTOMER_NOT_FOUND"));
    }

    @Test
    void O1_N2_customerNotActive() throws Exception {
        placeOrder(order(1004, "STANDARD", "PROD100", 1, null, "CARD"))
                .andExpect(status().isUnprocessableEntity())
                .andExpect(jsonPath("$.code").value("CUSTOMER_NOT_ACTIVE"));
        placeOrder(order(1005, "STANDARD", "PROD100", 1, null, "CARD"))
                .andExpect(status().isUnprocessableEntity())
                .andExpect(jsonPath("$.code").value("CUSTOMER_NOT_ACTIVE"));
    }

    @Test
    void O1_N3_bulkOrderByNonCorporateCustomer() throws Exception {
        placeOrder(order(1001, "BULK", "PROD100", 60, null, "CARD"))
                .andExpect(status().isUnprocessableEntity())
                .andExpect(jsonPath("$.code").value("BULK_REQUIRES_CORPORATE"));
    }

    @Test
    void O1_N4_bulkOrderBelowMinimumQuantity() throws Exception {
        placeOrder(order(1003, "BULK", "PROD100", 10, null, "INVOICE"))
                .andExpect(status().isUnprocessableEntity())
                .andExpect(jsonPath("$.code").value("BULK_MIN_QUANTITY"));
    }

    @Test
    void O1_N5_productDoesNotExist() throws Exception {
        placeOrder(order(1001, "STANDARD", "PROD999", 1, null, "CARD"))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("PRODUCT_NOT_FOUND"));
    }

    @Test
    void O1_N6_productNoLongerSold() throws Exception {
        placeOrder(order(1001, "STANDARD", "PROD400", 1, null, "CARD"))
                .andExpect(status().isUnprocessableEntity())
                .andExpect(jsonPath("$.code").value("PRODUCT_UNAVAILABLE"));
    }

    @Test
    void O1_N7_notEnoughStock() throws Exception {
        placeOrder(order(1001, "STANDARD", "PROD300", 1, null, "CARD"))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("OUT_OF_STOCK"));
        placeOrder(order(1001, "STANDARD", "PROD200", 5, null, "CARD"))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("OUT_OF_STOCK"));
    }

    @Test
    void O1_N8_couponMissingExpiredOrInactive() throws Exception {
        for (String coupon : new String[]{"NOPE", "EXPIRED5", "DISABLED20"}) {
            placeOrder(order(1001, "STANDARD", "PROD100", 1, coupon, "CARD"))
                    .andExpect(status().isUnprocessableEntity())
                    .andExpect(jsonPath("$.code").value("INVALID_COUPON"));
        }
    }

    @Test
    void O1_N9_invoiceByNonCorporateCustomer() throws Exception {
        placeOrder(order(1001, "STANDARD", "PROD100", 2, null, "INVOICE"))
                .andExpect(status().isUnprocessableEntity())
                .andExpect(jsonPath("$.code").value("PAYMENT_METHOD_NOT_ALLOWED"));
    }

    @Test
    void O1_N10_invoiceOverCreditLimit() throws Exception {
        placeOrder(order(1006, "STANDARD", "PROD500", 1, null, "INVOICE"))
                .andExpect(status().isUnprocessableEntity())
                .andExpect(jsonPath("$.code").value("CREDIT_LIMIT_EXCEEDED"));
    }

    @Test
    void O1_N11_cardPaymentDeclined() throws Exception {
        when(paymentClient.charge(any())).thenReturn(new ChargeResponse("DECLINED", null));
        placeOrder(order(1001, "STANDARD", "PROD500", 6, null, "CARD"))
                .andExpect(status().isPaymentRequired())
                .andExpect(jsonPath("$.code").value("PAYMENT_DECLINED"));
    }

    @Test
    void O1_V1_payloadFailsFieldValidation() throws Exception {
        String missingAddressAndZeroQuantity = """
                {"cartId":"CART-1","customerId":1001,"orderType":"STANDARD",
                 "items":[{"productId":"PROD100","quantity":0}],"paymentMethod":"CARD"}
                """;
        placeOrder(missingAddressAndZeroQuantity)
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_ERROR"));

        String unknownEnumValue = order(1001, "EXPRESS", "PROD100", 1, null, "CARD");
        placeOrder(unknownEnumValue)
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_ERROR"));
    }

    // ===================================================================
    // GET /orders/{orderId}?customerId=  (upstream: customer-portal-service)
    // ===================================================================

    @Test
    void O2_P1_ownerViewsOrder() throws Exception {
        mvc.perform(get("/orders/5001").param("customerId", "1001"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.orderId").value(5001))
                .andExpect(jsonPath("$.items[0].productId").value("PROD100"));
    }

    @Test
    void O2_N1_orderDoesNotExist() throws Exception {
        mvc.perform(get("/orders/9999").param("customerId", "1001"))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("ORDER_NOT_FOUND"));
    }

    @Test
    void O2_N2_orderBelongsToSomeoneElse() throws Exception {
        mvc.perform(get("/orders/5001").param("customerId", "1002"))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("NOT_ORDER_OWNER"));
    }

    @Test
    void O2_V1_customerIdMissing() throws Exception {
        mvc.perform(get("/orders/5001"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_ERROR"));
    }

    // ===================================================================
    // PUT /orders/{orderId}/cancel  (upstream: customer-portal-service)
    // ===================================================================

    @Test
    void O3_P1_cancelCardOrderIsRefunded() throws Exception {
        cancel(5001, 1001, "Changed my mind")
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("CANCELLED"));
        verify(paymentClient).refund(argThat((RefundRequest r) -> "PAY-5001".equals(r.paymentReference())));
    }

    @Test
    void O3_P2_cancelInvoiceOrderHasNoRefund() throws Exception {
        cancel(5002, 1003, "Project cancelled")
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("CANCELLED"));
        verify(paymentClient, never()).refund(any());
    }

    @Test
    void O3_N1_orderDoesNotExist() throws Exception {
        cancel(9999, 1001, "Changed my mind")
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("ORDER_NOT_FOUND"));
    }

    @Test
    void O3_N2_orderBelongsToSomeoneElse() throws Exception {
        cancel(5001, 1002, "Changed my mind")
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("NOT_ORDER_OWNER"));
    }

    @Test
    void O3_N3_orderAlreadyShipped() throws Exception {
        cancel(5003, 1001, "Changed my mind")
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("ORDER_ALREADY_SHIPPED"));
    }

    @Test
    void O3_N4_orderAlreadyCancelled() throws Exception {
        cancel(5004, 1002, "Changed my mind")
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("ORDER_ALREADY_CANCELLED"));
    }

    @Test
    void O3_V1_reasonMissing() throws Exception {
        mvc.perform(put("/orders/5001/cancel").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"customerId\":1001}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_ERROR"));
    }

    // ===================================================================
    // Helpers
    // ===================================================================

    private static String order(long customerId, String orderType, String productId, int quantity,
                                String couponCode, String paymentMethod) {
        String coupon = couponCode == null ? "null" : "\"" + couponCode + "\"";
        return """
                {"cartId":"CART-TEST","customerId":%d,"orderType":"%s",
                 "items":[{"productId":"%s","quantity":%d}],
                 "shippingAddress":"1 Main St, Austin, TX","couponCode":%s,"paymentMethod":"%s"}
                """.formatted(customerId, orderType, productId, quantity, coupon, paymentMethod);
    }

    private ResultActions placeOrder(String json) throws Exception {
        return mvc.perform(post("/orders").contentType(MediaType.APPLICATION_JSON).content(json));
    }

    private ResultActions cancel(long orderId, long customerId, String reason) throws Exception {
        String json = "{\"customerId\":%d,\"reason\":\"%s\"}".formatted(customerId, reason);
        return mvc.perform(put("/orders/" + orderId + "/cancel").contentType(MediaType.APPLICATION_JSON).content(json));
    }
}

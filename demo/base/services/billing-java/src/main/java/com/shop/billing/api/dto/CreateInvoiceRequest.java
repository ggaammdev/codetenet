package com.shop.billing.api.dto;

import jakarta.validation.Valid;
import jakarta.validation.constraints.Email;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Positive;
import jakarta.validation.constraints.PositiveOrZero;
import jakarta.validation.constraints.Size;
import java.util.List;

/**
 * Body of {@code POST /invoices}, sent by the orders service once an order is paid.
 */
public record CreateInvoiceRequest(
        @Positive long orderId,
        @Positive long customerId,
        @NotBlank @Email String customerEmail,
        @NotBlank @Pattern(regexp = "[A-Z]{2}") String countryCode,
        @NotBlank @Pattern(regexp = "[A-Z]{3}") String currency,
        @NotBlank @Size(max = 64) String paymentId,
        @NotEmpty @Size(max = 50) List<@Valid Line> lines) {

    public record Line(
            @NotBlank @Size(max = 40) String sku,
            @NotBlank @Size(max = 200) String description,
            @Min(1) int quantity,
            @PositiveOrZero long unitPriceCents) {
    }
}

package com.shop.billing.api.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Positive;
import jakarta.validation.constraints.Size;

/**
 * Body of {@code POST /invoices/{invoiceId}/refunds}.
 *
 * @param amountCents how much to pay back, in cents of {@code currency}
 * @param currency must be the invoice's currency
 * @param reason the reason shown on the credit note
 */
public record RefundRequest(
        @Positive long amountCents,
        @NotBlank @Pattern(regexp = "[A-Z]{3}") String currency,
        @NotBlank @Size(max = 200) String reason) {
}

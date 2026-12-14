package com.shop.billing.domain;

import java.time.Instant;

/**
 * Money paid back to the customer for an invoice, in cents of the invoice's currency.
 * Refunds above the approval limit wait for a person in finance to approve them.
 */
public record Refund(
        long id,
        long invoiceId,
        long amountCents,
        String reason,
        Status status,
        boolean partial,
        String payoutId,
        Instant createdAt) {

    public enum Status {
        PENDING_APPROVAL,
        APPROVED,
        PAID,
        FAILED
    }

    public Refund withStatus(Status newStatus, String newPayoutId) {
        return new Refund(id, invoiceId, amountCents, reason, newStatus, partial, newPayoutId, createdAt);
    }
}

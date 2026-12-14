package com.shop.billing.domain;

import java.time.Instant;
import java.time.LocalDate;
import java.util.List;

/**
 * An invoice for one paid order. All amounts are in cents of {@code currency}.
 */
public record Invoice(
        long id,
        long orderId,
        long customerId,
        String customerEmail,
        String countryCode,
        String currency,
        String paymentId,
        List<InvoiceLine> lines,
        long netCents,
        long taxCents,
        Status status,
        Instant issuedAt,
        LocalDate dueDate) {

    public enum Status {
        OPEN,
        PAID,
        CANCELLED,
        REFUNDED
    }

    public Invoice {
        lines = List.copyOf(lines);
    }

    public long totalCents() {
        return netCents + taxCents;
    }

    public boolean isOverdue(LocalDate today) {
        return status == Status.OPEN && today.isAfter(dueDate);
    }

    public Invoice withStatus(Status newStatus) {
        return new Invoice(id, orderId, customerId, customerEmail, countryCode, currency, paymentId,
                lines, netCents, taxCents, newStatus, issuedAt, dueDate);
    }
}

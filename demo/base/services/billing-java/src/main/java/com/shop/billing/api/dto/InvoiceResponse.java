package com.shop.billing.api.dto;

import com.shop.billing.domain.Invoice;
import java.time.Instant;
import java.time.LocalDate;
import java.util.List;

/**
 * An invoice as the API returns it. Amounts are in cents.
 */
public record InvoiceResponse(
        long id,
        long orderId,
        long customerId,
        String currency,
        long netCents,
        long taxCents,
        long totalCents,
        String status,
        Instant issuedAt,
        LocalDate dueDate,
        List<Line> lines) {

    public record Line(String sku, String description, int quantity, long unitPriceCents, long netCents) {
    }

    public static InvoiceResponse from(Invoice invoice) {
        List<Line> lines = invoice.lines().stream()
                .map(line -> new Line(line.sku(), line.description(), line.quantity(), line.unitPriceCents(),
                        line.netCents()))
                .toList();
        return new InvoiceResponse(invoice.id(), invoice.orderId(), invoice.customerId(), invoice.currency(),
                invoice.netCents(), invoice.taxCents(), invoice.totalCents(), invoice.status().name(),
                invoice.issuedAt(), invoice.dueDate(), lines);
    }
}

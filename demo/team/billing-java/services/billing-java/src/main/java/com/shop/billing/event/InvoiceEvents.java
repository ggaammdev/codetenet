package com.shop.billing.event;

import com.shop.billing.domain.Invoice;
import java.time.Instant;
import java.util.Map;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.stereotype.Component;

/**
 * Publishes invoice events to the topic {@code billing.invoices.v1}, keyed by the invoice's ID.
 * Every time in an event is a number of epoch milliseconds (UTC), for example
 * {@code 1793611800000}.
 */
@Component
public class InvoiceEvents {

    public static final String TOPIC = "billing.invoices.v1";

    private final KafkaTemplate<String, Map<String, Object>> kafka;

    public InvoiceEvents(KafkaTemplate<String, Map<String, Object>> kafka) {
        this.kafka = kafka;
    }

    public void issued(Invoice invoice) {
        send(invoice, Map.of(
                "type", "invoice.issued",
                "invoiceId", invoice.id(),
                "orderId", invoice.orderId(),
                "currency", invoice.currency(),
                "totalCents", invoice.totalCents(),
                "occurredAt", invoice.issuedAt().toEpochMilli()));
    }

    public void paid(Invoice invoice, Instant paidAt) {
        send(invoice, Map.of(
                "type", "invoice.paid",
                "invoiceId", invoice.id(),
                "orderId", invoice.orderId(),
                "totalCents", invoice.totalCents(),
                "occurredAt", paidAt.toEpochMilli()));
    }

    public void cancelled(Invoice invoice, Instant cancelledAt) {
        send(invoice, Map.of(
                "type", "invoice.cancelled",
                "invoiceId", invoice.id(),
                "orderId", invoice.orderId(),
                "occurredAt", cancelledAt.toEpochMilli()));
    }

    private void send(Invoice invoice, Map<String, Object> event) {
        kafka.send(TOPIC, String.valueOf(invoice.id()), event);
    }
}

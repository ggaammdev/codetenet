package com.shop.billing.client;

import com.shop.billing.client.LedgerClient.LedgerUnavailableException;
import com.shop.billing.config.BillingProperties;
import com.shop.billing.domain.Invoice;
import java.time.Instant;
import java.util.Map;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

/**
 * Settles paid invoices in the ledger service, and reverses the settlement when an invoice is
 * cancelled. Times are sent as epoch milliseconds (UTC), as in every event and export of billing.
 */
@Component
public class LedgerSettlementClient {

    private static final Logger log = LoggerFactory.getLogger(LedgerSettlementClient.class);

    private final RestClient http;

    public LedgerSettlementClient(RestClient.Builder builder, BillingProperties properties) {
        this.http = builder.baseUrl(properties.ledgerUrl().toString()).build();
    }

    public void settle(Invoice invoice, Instant paidAt) {
        Map<String, Object> settlement = Map.of(
                "reference", "INV-" + invoice.id(),
                "paymentId", invoice.paymentId(),
                "currency", invoice.currency(),
                "amountCents", invoice.totalCents(),
                "settledAt", paidAt.toEpochMilli());
        post("/settlements", settlement, invoice);
    }

    public void reverse(Invoice invoice, Instant cancelledAt) {
        Map<String, Object> reversal = Map.of(
                "reference", "INV-" + invoice.id(),
                "reason", "invoice cancelled",
                "reversedAt", cancelledAt.toEpochMilli());
        post("/settlements/reversals", reversal, invoice);
    }

    private void post(String path, Map<String, Object> body, Invoice invoice) {
        try {
            http.post().uri(path).body(body).retrieve().toBodilessEntity();
        } catch (RestClientException e) {
            log.error("Ledger call {} for invoice {} failed", path, invoice.id(), e);
            throw new LedgerUnavailableException("Ledger call " + path + " for invoice " + invoice.id() + " failed", e);
        }
    }
}

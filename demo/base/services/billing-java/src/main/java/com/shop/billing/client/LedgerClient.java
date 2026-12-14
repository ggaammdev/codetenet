package com.shop.billing.client;

import com.shop.billing.config.BillingProperties;
import com.shop.billing.domain.Invoice;
import java.util.Map;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

/**
 * Books invoices in the ledger service, the company's accounting system.
 */
@Component
public class LedgerClient {

    private static final Logger log = LoggerFactory.getLogger(LedgerClient.class);

    private final RestClient http;

    public LedgerClient(RestClient.Builder builder, BillingProperties properties) {
        this.http = builder.baseUrl(properties.ledgerUrl().toString()).build();
    }

    public void book(Invoice invoice) {
        Map<String, Object> entry = Map.of(
                "reference", "INV-" + invoice.id(),
                "currency", invoice.currency(),
                "netCents", invoice.netCents(),
                "taxCents", invoice.taxCents(),
                "countryCode", invoice.countryCode());
        try {
            http.post().uri("/entries").body(entry).retrieve().toBodilessEntity();
        } catch (RestClientException e) {
            log.error("Booking invoice {} in the ledger failed", invoice.id(), e);
            throw new LedgerUnavailableException("Invoice " + invoice.id() + " could not be booked", e);
        }
    }

    /** Thrown when the ledger can't be reached or refuses an entry. */
    public static class LedgerUnavailableException extends RuntimeException {
        public LedgerUnavailableException(String message, Throwable cause) {
            super(message, cause);
        }
    }
}

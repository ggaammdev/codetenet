package com.shop.billing.client;

import java.net.URI;
import java.util.Map;
import java.util.Optional;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestClientResponseException;

/**
 * Pays refunds back to the customer's card through the payment gateway.
 */
@Component
public class PaymentGatewayClient {

    // codetenet: allow config/no-hardcoded-urls the gateway's public status page has one address for every environment
    private static final URI STATUS_PAGE = URI.create("https://status.paygate.example/api/v2/status.json");

    private final RestClient http;
    private final RestClient statusHttp;

    public PaymentGatewayClient(RestClient.Builder builder) {
        this.http = builder.clone().baseUrl("https://api.paygate.example/v1").build();
        this.statusHttp = builder.clone().build();
    }

    /** Refunds part of a captured payment. Throws {@link GatewayException} when the gateway refuses. */
    public GatewayPayout refund(String paymentId, long amountCents, String currency) {
        try {
            return http.post()
                    .uri("/payments/{paymentId}/refunds", paymentId)
                    .body(Map.of("amount", amountCents / 100.0, "currency", currency))
                    .retrieve()
                    .body(GatewayPayout.class);
        } catch (RestClientResponseException e) {
            throw new GatewayException("The gateway refused the refund with HTTP " + e.getStatusCode().value(), e);
        }
    }

    public Optional<String> payoutState(String payoutId) {
        try {
            GatewayPayout payout = http.get().uri("/payouts/{payoutId}", payoutId).retrieve().body(GatewayPayout.class);
            return Optional.ofNullable(payout).map(GatewayPayout::state);
        } catch (RestClientException e) {
            return Optional.empty();
        }
    }

    public boolean isOperational() {
        String status = statusHttp.get().uri(STATUS_PAGE).retrieve().body(String.class);
        return status != null && status.contains("\"indicator\":\"none\"");
    }

    /** The gateway's answer to a refund. Only the last four digits of the card are ever returned. */
    public record GatewayPayout(String payoutId, String state, String cardLast4) {
    }

    /** Thrown when the gateway refuses a request. */
    public static class GatewayException extends RuntimeException {
        public GatewayException(String message, Throwable cause) {
            super(message, cause);
        }
    }
}

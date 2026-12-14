package com.shop.billing.api;

import com.shop.billing.client.LedgerClient.LedgerUnavailableException;
import com.shop.billing.client.PaymentGatewayClient.GatewayException;
import java.util.Map;
import java.util.NoSuchElementException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

/**
 * Turns the exceptions the services throw on purpose into HTTP responses.
 */
@RestControllerAdvice
public class ApiExceptionHandler {

    private static final Logger log = LoggerFactory.getLogger(ApiExceptionHandler.class);

    @ExceptionHandler(NoSuchElementException.class)
    public ResponseEntity<Map<String, String>> notFound(NoSuchElementException e) {
        return ResponseEntity.status(HttpStatus.NOT_FOUND).body(Map.of("error", e.getMessage()));
    }

    @ExceptionHandler(IllegalStateException.class)
    public ResponseEntity<Map<String, String>> conflict(IllegalStateException e) {
        log.warn("Request rejected: {}", e.getMessage(), e);
        return ResponseEntity.status(HttpStatus.CONFLICT).body(Map.of("error", e.getMessage()));
    }

    @ExceptionHandler(LedgerUnavailableException.class)
    public ResponseEntity<Map<String, String>> upstream(LedgerUnavailableException e) {
        log.error("Ledger call failed", e);
        return ResponseEntity.status(HttpStatus.BAD_GATEWAY).body(Map.of("error", "The ledger is unavailable"));
    }

    @ExceptionHandler(GatewayException.class)
    public ResponseEntity<Map<String, String>> gateway(GatewayException e) {
        log.error("Payment gateway call failed", e);
        return ResponseEntity.status(HttpStatus.BAD_GATEWAY).body(Map.of("error", "The payment gateway is unavailable"));
    }
}

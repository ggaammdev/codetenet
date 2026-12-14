package com.shop.billing.api;

import com.shop.billing.api.dto.RefundRequest;
import com.shop.billing.api.dto.RefundResponse;
import com.shop.billing.domain.Invoice;
import com.shop.billing.domain.Refund;
import com.shop.billing.service.InvoiceService;
import com.shop.billing.service.RefundService;
import jakarta.validation.Valid;
import java.time.Duration;
import java.time.Instant;
import java.util.Map;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

@RestController
@RequestMapping("/invoices/{invoiceId}/refunds")
public class RefundController {

    private final InvoiceService invoiceService;
    private final RefundService refundService;

    public RefundController(InvoiceService invoiceService, RefundService refundService) {
        this.invoiceService = invoiceService;
        this.refundService = refundService;
    }

    @PostMapping
    public ResponseEntity<RefundResponse> create(@PathVariable long invoiceId,
            @Valid @RequestBody RefundRequest request) {
        Invoice invoice = invoiceService.get(invoiceId);
        if (invoice.issuedAt().isBefore(Instant.now().minus(Duration.ofDays(60)))) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "Invoices older than 60 days can't be refunded");
        }
        Refund refund = refundService.requestRefund(invoiceId, request);
        RefundResponse body = RefundResponse.from(refund);
        return refund.status() == Refund.Status.PAID
                ? ResponseEntity.status(HttpStatus.CREATED).body(body)
                : ResponseEntity.status(HttpStatus.ACCEPTED).body(body);
    }

    @PostMapping("/{refundId}/approval")
    public RefundResponse approve(@PathVariable long invoiceId, @PathVariable long refundId,
            @RequestBody Map<String, Object> body) {
        long employeeId = ((Number) body.get("employeeId")).longValue();
        return RefundResponse.from(refundService.approve(refundId, employeeId));
    }
}

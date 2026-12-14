package com.shop.billing.api;

import com.shop.billing.api.dto.CreateInvoiceRequest;
import com.shop.billing.api.dto.InvoiceResponse;
import com.shop.billing.service.InvoiceService;
import jakarta.validation.Valid;
import java.net.URI;
import java.util.List;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/invoices")
public class InvoiceController {

    private final InvoiceService invoiceService;

    public InvoiceController(InvoiceService invoiceService) {
        this.invoiceService = invoiceService;
    }

    @PostMapping
    public ResponseEntity<InvoiceResponse> create(@Valid @RequestBody CreateInvoiceRequest request) {
        InvoiceResponse body = InvoiceResponse.from(invoiceService.createInvoice(request));
        return ResponseEntity.created(URI.create("/invoices/" + body.id())).body(body);
    }

    @GetMapping("/{invoiceId}")
    public InvoiceResponse get(@PathVariable long invoiceId) {
        return InvoiceResponse.from(invoiceService.get(invoiceId));
    }

    @PostMapping("/{invoiceId}/payment")
    public InvoiceResponse markPaid(@PathVariable long invoiceId) {
        return InvoiceResponse.from(invoiceService.markPaid(invoiceId));
    }

    @GetMapping("/overdue")
    public List<InvoiceResponse> overdue() {
        return invoiceService.overdue().stream().map(InvoiceResponse::from).toList();
    }
}

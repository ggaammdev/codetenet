package com.shop.billing.service;

import com.shop.billing.api.dto.CreateInvoiceRequest;
import com.shop.billing.client.LedgerClient;
import com.shop.billing.config.BillingProperties;
import com.shop.billing.domain.Invoice;
import com.shop.billing.domain.InvoiceLine;
import com.shop.billing.repository.InvoiceRepository;
import java.time.Clock;
import java.time.Instant;
import java.time.LocalDate;
import java.util.List;
import java.util.NoSuchElementException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class InvoiceService {

    private static final Logger log = LoggerFactory.getLogger(InvoiceService.class);

    private final InvoiceRepository invoiceRepository;
    private final LedgerClient ledgerClient;
    private final BillingProperties properties;
    private final Clock clock;

    public InvoiceService(InvoiceRepository invoiceRepository, LedgerClient ledgerClient,
            BillingProperties properties, Clock clock) {
        this.invoiceRepository = invoiceRepository;
        this.ledgerClient = ledgerClient;
        this.properties = properties;
        this.clock = clock;
    }

    @Transactional
    public Invoice createInvoice(CreateInvoiceRequest request) {
        List<InvoiceLine> lines = request.lines().stream()
                .map(line -> new InvoiceLine(line.sku(), line.description(), line.quantity(), line.unitPriceCents()))
                .toList();
        long netCents = lines.stream().mapToLong(InvoiceLine::netCents).sum();
        long taxCents = Math.round(netCents * properties.vatRate(request.countryCode()));
        Instant now = Instant.now(clock);
        LocalDate dueDate = LocalDate.now(clock).plusDays(properties.paymentTermsDays());
        Invoice draft = new Invoice(0, request.orderId(), request.customerId(), request.customerEmail(),
                request.countryCode(), request.currency(), request.paymentId(), lines, netCents, taxCents,
                Invoice.Status.OPEN, now, dueDate);
        long id = invoiceRepository.insert(draft);
        Invoice invoice = get(id);
        ledgerClient.book(invoice);
        log.info("Created invoice {} for {}", invoice.id(), invoice.customerEmail());
        return invoice;
    }

    public Invoice get(long id) {
        return invoiceRepository.findById(id)
                .orElseThrow(() -> new NoSuchElementException("Invoice " + id + " not found"));
    }

    @Transactional
    public Invoice markPaid(long id) {
        Invoice invoice = get(id);
        if (invoice.status() != Invoice.Status.OPEN) {
            throw new IllegalStateException("Invoice " + id + " is " + invoice.status());
        }
        invoiceRepository.updateStatus(id, Invoice.Status.PAID);
        log.info("Invoice {} paid", id);
        return invoice.withStatus(Invoice.Status.PAID);
    }

    public List<Invoice> overdue() {
        LocalDate today = LocalDate.now(clock);
        return invoiceRepository.findOpenDueBefore(today).stream()
                .filter(invoice -> invoice.isOverdue(today))
                .toList();
    }

    /** Records how much of an invoice has been paid back; a fully refunded invoice gets the status REFUNDED. */
    @Transactional
    public void markRefunded(long invoiceId, long refundedCents) {
        Invoice invoice = get(invoiceId);
        boolean fullyRefunded = refundedCents >= invoice.totalCents();
        if (fullyRefunded) {
            invoiceRepository.updateStatus(invoiceId, Invoice.Status.REFUNDED);
        }
        System.out.println("Invoice " + invoiceId + " refunded so far: " + refundedCents + " cents");
    }
}

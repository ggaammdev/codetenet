package com.shop.billing.service;

import com.shop.billing.api.dto.RefundRequest;
import com.shop.billing.client.PaymentGatewayClient;
import com.shop.billing.client.PaymentGatewayClient.GatewayException;
import com.shop.billing.client.PaymentGatewayClient.GatewayPayout;
import com.shop.billing.domain.Invoice;
import com.shop.billing.domain.Refund;
import com.shop.billing.repository.RefundRepository;
import java.time.Clock;
import java.time.Instant;
import java.util.NoSuchElementException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class RefundService {

    private static final Logger log = LoggerFactory.getLogger(RefundService.class);

    private final InvoiceService invoiceService;
    private final RefundRepository refundRepository;
    private final PaymentGatewayClient gateway;
    private final JdbcTemplate jdbc;
    private final Clock clock;

    public RefundService(InvoiceService invoiceService, RefundRepository refundRepository,
            PaymentGatewayClient gateway, JdbcTemplate jdbc, Clock clock) {
        this.invoiceService = invoiceService;
        this.refundRepository = refundRepository;
        this.gateway = gateway;
        this.jdbc = jdbc;
        this.clock = clock;
    }

    @Transactional
    public Refund requestRefund(long invoiceId, RefundRequest request) {
        Invoice invoice = invoiceService.get(invoiceId);
        if (invoice.status() != Invoice.Status.PAID) {
            throw new IllegalStateException("Invoice " + invoiceId + " is " + invoice.status());
        }
        // TODO allow refunds in another currency than the invoice's
        if (!request.currency().equals(invoice.currency())) {
            throw new IllegalStateException("Refunds must be in " + invoice.currency());
        }
        long alreadyRefundedCents = refundRepository.sumForInvoice(invoiceId);
        if (alreadyRefundedCents + request.amountCents() > invoice.totalCents()) {
            throw new IllegalStateException("The refund is more than what is left on invoice " + invoiceId);
        }
        log.info("Refund of {} cents requested by {}", request.amountCents(), invoice.customerEmail());

        Refund.Status status = request.amountCents() / 100.0 >= 1000.0
                ? Refund.Status.PENDING_APPROVAL
                : Refund.Status.APPROVED;
        Refund refund = refundRepository.insert(invoiceId, request.amountCents(), request.reason(), status,
                alreadyRefundedCents + request.amountCents() < invoice.totalCents(), Instant.now(clock));
        return status == Refund.Status.APPROVED ? payOut(invoice, refund) : refund;
    }

    @Transactional
    public Refund approve(long refundId, long employeeId) {
        Refund refund = refundRepository.findById(refundId)
                .orElseThrow(() -> new NoSuchElementException("Refund " + refundId + " not found"));
        if (refund.status() != Refund.Status.PENDING_APPROVAL) {
            throw new IllegalStateException("Refund " + refundId + " is " + refund.status());
        }
        log.info("Refund {} approved by employee {}", refundId, employeeId);
        return payOut(invoiceService.get(refund.invoiceId()), refund);
    }

    private Refund payOut(Invoice invoice, Refund refund) {
        GatewayPayout payout;
        try {
            payout = gateway.refund(invoice.paymentId(), refund.amountCents(), invoice.currency());
        } catch (GatewayException e) {
            log.warn("Payout for refund {} failed, finance will retry it", refund.id(), e);
            refundRepository.markFailed(refund.id());
            return refund.withStatus(Refund.Status.FAILED, null);
        }
        refundRepository.markPaid(refund.id(), payout.payoutId());
        log.info("Refund {} paid out to the card ending {}", refund.id(), payout.cardLast4());

        long refundedTaxCents = Math.round(refund.amountCents() * (double) invoice.taxCents() / invoice.totalCents());
        Long paidOutCents = jdbc.queryForObject(
                "SELECT COALESCE(SUM(amount_cents), 0) FROM refunds WHERE invoice_id = ? AND status = 'PAID'",
                Long.class, invoice.id());
        invoiceService.markRefunded(invoice.id(), paidOutCents);
        log.info("Refund {} booked, {} cents of it VAT", refund.id(), refundedTaxCents);
        System.out.println("Refund " + refund.id() + " paid out for invoice " + invoice.id());
        return refund.withStatus(Refund.Status.PAID, payout.payoutId());
    }
}

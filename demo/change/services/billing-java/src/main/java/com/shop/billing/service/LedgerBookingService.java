package com.shop.billing.service;

import com.shop.billing.client.LedgerClient;
import com.shop.billing.client.LedgerClient.LedgerUnavailableException;
import com.shop.billing.domain.Invoice;
import java.util.List;
import org.springframework.stereotype.Service;

/**
 * Books paid invoices in the ledger. The nightly booking job reads the results
 * and books the failed invoices again on its next run.
 */
@Service
public class LedgerBookingService {

    private final LedgerClient ledger;

    public LedgerBookingService(LedgerClient ledger) {
        this.ledger = ledger;
    }

    public List<BookingResult> bookAll(List<Invoice> invoices) {
        return invoices.stream().map(this::book).toList();
    }

    public BookingResult book(Invoice invoice) {
        try {
            ledger.book(invoice);
            return BookingResult.booked(invoice.id());
        } catch (LedgerUnavailableException e) {
            return BookingResult.failed(invoice.id(), e);
        }
    }

    /** The outcome of booking one invoice; {@code failure} is set when it was not booked. */
    public record BookingResult(long invoiceId, LedgerUnavailableException failure) {

        static BookingResult booked(long invoiceId) {
            return new BookingResult(invoiceId, null);
        }

        static BookingResult failed(long invoiceId, LedgerUnavailableException failure) {
            return new BookingResult(invoiceId, failure);
        }

        public boolean isBooked() {
            return failure == null;
        }
    }
}

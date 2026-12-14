package com.shop.billing.service;

import com.shop.billing.repository.InvoiceRepository;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Moves a customer's open invoices to the billing address they chose in their
 * account.
 */
@Service
public class BillingAddressService {

    private static final Logger log = LoggerFactory.getLogger(BillingAddressService.class);

    private final InvoiceRepository invoiceRepository;

    public BillingAddressService(InvoiceRepository invoiceRepository) {
        this.invoiceRepository = invoiceRepository;
    }

    @Transactional
    public int useBillingAddress(long customerId, long billingAddressId) {
        int updatedInvoices = invoiceRepository.setBillingAddressOfOpenInvoices(customerId, billingAddressId);
        log.info("{} open invoices of customer {} now use billing address {}",
                updatedInvoices, customerId, billingAddressId);
        return updatedInvoices;
    }
}

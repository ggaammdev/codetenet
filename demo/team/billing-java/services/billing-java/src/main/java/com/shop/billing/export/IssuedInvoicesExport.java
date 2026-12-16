package com.shop.billing.export;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.shop.billing.domain.Invoice;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.io.Writer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDate;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

/**
 * Writes the invoices issued on one day for the finance team's reports, one JSON object per line.
 * Times are epoch milliseconds (UTC), as in every event and request of billing.
 */
@Component
public class IssuedInvoicesExport {

    private static final Logger log = LoggerFactory.getLogger(IssuedInvoicesExport.class);

    private final ObjectMapper json;

    public IssuedInvoicesExport(ObjectMapper json) {
        this.json = json;
    }

    public Path write(List<Invoice> invoices, LocalDate day, Path folder) {
        Path target = folder.resolve("invoices-" + day + ".jsonl");
        try (Writer out = Files.newBufferedWriter(target, StandardCharsets.UTF_8)) {
            for (Invoice invoice : invoices) {
                out.write(json.writeValueAsString(exportRow(invoice)));
                out.write('\n');
            }
        } catch (IOException e) {
            throw new UncheckedIOException("Writing the finance export " + target + " failed", e);
        }
        log.info("Finance export for {} written: {} invoices", day, invoices.size());
        return target;
    }

    static Map<String, Object> exportRow(Invoice invoice) {
        Map<String, Object> row = new LinkedHashMap<>();
        row.put("invoiceId", invoice.id());
        row.put("orderId", invoice.orderId());
        row.put("customerId", invoice.customerId());
        row.put("currency", invoice.currency());
        row.put("netCents", invoice.netCents());
        row.put("taxCents", invoice.taxCents());
        row.put("issuedAt", invoice.issuedAt().toEpochMilli());
        return row;
    }
}

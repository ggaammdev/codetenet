package com.shop.billing.export;

import java.io.PrintWriter;
import java.io.Writer;
import java.sql.Timestamp;
import java.time.LocalDate;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

/**
 * Writes the paid refunds of a period as CSV, one credit note per line, for the
 * monthly hand-over to accounting.
 */
@Component
public class CreditNoteCsvExporter {

    private static final String HEADER = "refund_id,invoice_id,amount_cents,currency,paid_at";

    private final JdbcTemplate jdbc;

    public CreditNoteCsvExporter(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    /** Writes the refunds paid from {@code from} up to and including {@code to}. */
    public void export(LocalDate from, LocalDate to, Writer out) {
        PrintWriter writer = new PrintWriter(out);
        writer.println(HEADER);
        jdbc.query("""
                SELECT r.id, r.invoice_id, r.amount_cents, i.currency, r.created_at
                  FROM refunds r JOIN invoices i ON i.id = r.invoice_id
                 WHERE r.status = 'PAID' AND r.created_at >= ? AND r.created_at < ?
                 ORDER BY r.id
                """,
                rs -> {
                    Timestamp paidAt = rs.getTimestamp("created_at");
                    writer.println(String.join(",",
                            Long.toString(rs.getLong("id")),
                            Long.toString(rs.getLong("invoice_id")),
                            Long.toString(rs.getLong("amount_cents")),
                            rs.getString("currency"),
                            paidAt.toInstant().toString()));
                },
                from, to.plusDays(1));
        writer.flush();
    }
}

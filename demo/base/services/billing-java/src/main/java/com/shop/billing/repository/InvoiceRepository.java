package com.shop.billing.repository;

import com.shop.billing.domain.Invoice;
import com.shop.billing.domain.InvoiceLine;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Timestamp;
import java.time.LocalDate;
import java.util.List;
import java.util.Optional;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.stereotype.Repository;

@Repository
public class InvoiceRepository {

    private static final String SELECT_INVOICE = """
            SELECT id, order_id, customer_id, customer_email, country_code, currency, payment_id,
                   net_cents, tax_cents, status, issued_at, due_date
              FROM invoices
            """;

    private final JdbcTemplate jdbc;

    public InvoiceRepository(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public Optional<Invoice> findById(long id) {
        List<Invoice> found = jdbc.query(SELECT_INVOICE + " WHERE id = ?", this::mapInvoice, id);
        return found.stream().findFirst();
    }

    public List<Invoice> findOpenDueBefore(LocalDate date) {
        return jdbc.query(SELECT_INVOICE + " WHERE status = 'OPEN' AND due_date < ? ORDER BY due_date",
                this::mapInvoice, date);
    }

    public long insert(Invoice invoice) {
        GeneratedKeyHolder keys = new GeneratedKeyHolder();
        jdbc.update(connection -> {
            var statement = connection.prepareStatement("""
                    INSERT INTO invoices (order_id, customer_id, customer_email, country_code, currency,
                                          payment_id, net_cents, tax_cents, status, issued_at, due_date)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, new String[] {"id"});
            statement.setLong(1, invoice.orderId());
            statement.setLong(2, invoice.customerId());
            statement.setString(3, invoice.customerEmail());
            statement.setString(4, invoice.countryCode());
            statement.setString(5, invoice.currency());
            statement.setString(6, invoice.paymentId());
            statement.setLong(7, invoice.netCents());
            statement.setLong(8, invoice.taxCents());
            statement.setString(9, invoice.status().name());
            statement.setTimestamp(10, Timestamp.from(invoice.issuedAt()));
            statement.setObject(11, invoice.dueDate());
            return statement;
        }, keys);
        long id = keys.getKey().longValue();
        for (InvoiceLine line : invoice.lines()) {
            jdbc.update("INSERT INTO invoice_lines (invoice_id, sku, description, quantity, unit_price_cents) VALUES (?, ?, ?, ?, ?)",
                    id, line.sku(), line.description(), line.quantity(), line.unitPriceCents());
        }
        return id;
    }

    public void updateStatus(long id, Invoice.Status status) {
        jdbc.update("UPDATE invoices SET status = ? WHERE id = ?", status.name(), id);
    }

    private Invoice mapInvoice(ResultSet rs, int rowNum) throws SQLException {
        long id = rs.getLong("id");
        List<InvoiceLine> lines = jdbc.query(
                "SELECT sku, description, quantity, unit_price_cents FROM invoice_lines WHERE invoice_id = ? ORDER BY id",
                (line, n) -> new InvoiceLine(line.getString("sku"), line.getString("description"),
                        line.getInt("quantity"), line.getLong("unit_price_cents")),
                id);
        return new Invoice(id, rs.getLong("order_id"), rs.getLong("customer_id"), rs.getString("customer_email"),
                rs.getString("country_code"), rs.getString("currency"), rs.getString("payment_id"), lines,
                rs.getLong("net_cents"), rs.getLong("tax_cents"), Invoice.Status.valueOf(rs.getString("status")),
                rs.getTimestamp("issued_at").toInstant(), rs.getObject("due_date", LocalDate.class));
    }
}

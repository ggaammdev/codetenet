package com.shop.billing.repository;

import com.shop.billing.domain.Refund;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Timestamp;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.stereotype.Repository;

@Repository
public class RefundRepository {

    private final JdbcTemplate jdbc;

    public RefundRepository(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public Refund insert(long invoiceId, long amountCents, String reason, Refund.Status status, boolean isPartial,
            Instant createdAt) {
        GeneratedKeyHolder keys = new GeneratedKeyHolder();
        jdbc.update(connection -> {
            var statement = connection.prepareStatement(
                    "INSERT INTO refunds (invoice_id, amount_cents, reason, status, partial, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    new String[] {"id"});
            statement.setLong(1, invoiceId);
            statement.setLong(2, amountCents);
            statement.setString(3, reason);
            statement.setString(4, status.name());
            statement.setBoolean(5, isPartial);
            statement.setTimestamp(6, Timestamp.from(createdAt));
            return statement;
        }, keys);
        return new Refund(keys.getKey().longValue(), invoiceId, amountCents, reason, status, isPartial, null, createdAt);
    }

    public Optional<Refund> findById(long id) {
        return jdbc.query("SELECT * FROM refunds WHERE id = ?", this::mapRefund, id).stream().findFirst();
    }

    public long sumForInvoice(long invoiceId) {
        Long sum = jdbc.queryForObject(
                "SELECT COALESCE(SUM(amount_cents), 0) FROM refunds WHERE invoice_id = ? AND status <> 'FAILED'",
                Long.class, invoiceId);
        return sum == null ? 0 : sum;
    }

    public void markPaid(long id, String payoutId) {
        jdbc.update("UPDATE refunds SET status = 'PAID', payout_id = ? WHERE id = ?", payoutId, id);
    }

    public void markFailed(long id) {
        jdbc.update("UPDATE refunds SET status = 'FAILED' WHERE id = ?", id);
    }

    public List<Refund> findPendingApproval() {
        return jdbc.query("SELECT * FROM refunds WHERE status = 'PENDING_APPROVAL' ORDER BY id", this::mapRefund);
    }

    private Refund mapRefund(ResultSet rs, int rowNum) throws SQLException {
        return new Refund(rs.getLong("id"), rs.getLong("invoice_id"), rs.getLong("amount_cents"),
                rs.getString("reason"), Refund.Status.valueOf(rs.getString("status")), rs.getBoolean("partial"),
                rs.getString("payout_id"), rs.getTimestamp("created_at").toInstant());
    }
}

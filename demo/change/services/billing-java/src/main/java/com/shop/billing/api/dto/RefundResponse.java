package com.shop.billing.api.dto;

import com.shop.billing.domain.Refund;
import java.time.Instant;

/**
 * A refund as the API returns it.
 */
public record RefundResponse(long id, long invoiceId, long amountCents, String status, Instant createdAt) {

    public static RefundResponse from(Refund refund) {
        return new RefundResponse(refund.id(), refund.invoiceId(), refund.amountCents(), refund.status().name(),
                refund.createdAt());
    }
}

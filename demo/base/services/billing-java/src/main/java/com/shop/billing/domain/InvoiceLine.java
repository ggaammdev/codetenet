package com.shop.billing.domain;

import java.util.Objects;

/**
 * One line of an invoice. Prices are in cents of the invoice's currency.
 *
 * @param sku the product's stock keeping unit
 * @param description the text printed on the invoice
 * @param quantity how many units were sold, at least 1
 * @param unitPriceCents the net price of one unit
 */
public record InvoiceLine(String sku, String description, int quantity, long unitPriceCents) {

    public InvoiceLine {
        Objects.requireNonNull(sku, "sku");
        Objects.requireNonNull(description, "description");
        if (quantity < 1) {
            throw new IllegalArgumentException("quantity must be at least 1");
        }
        if (unitPriceCents < 0) {
            throw new IllegalArgumentException("unitPriceCents must not be negative");
        }
    }

    /** The net total of this line in cents. */
    public long netCents() {
        return Math.multiplyExact(unitPriceCents, (long) quantity);
    }
}

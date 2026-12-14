package com.shop.billing.config;

import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.NotNull;
import java.net.URI;
import java.time.Duration;
import java.util.Map;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.validation.annotation.Validated;

/**
 * Settings under {@code billing.*} in application.yml. Every address of another
 * service is configured here, per environment.
 *
 * @param ledgerUrl base address of the ledger service
 * @param paymentTermsDays days between issuing an invoice and its due date
 * @param vatRates VAT rate per ISO country code, for example {@code DE: 0.19}
 * @param defaultCurrency currency used when an order doesn't name one
 * @param httpTimeout timeout for calls to other services
 */
@Validated
@ConfigurationProperties(prefix = "billing")
public record BillingProperties(
        @NotNull URI ledgerUrl,
        @Min(1) int paymentTermsDays,
        @NotEmpty Map<String, Double> vatRates,
        @NotBlank String defaultCurrency,
        @NotNull Duration httpTimeout) {

    /** Returns the VAT rate for a country, or fails for a country we don't sell to. */
    public double vatRate(String countryCode) {
        Double rate = vatRates.get(countryCode);
        if (rate == null) {
            throw new IllegalStateException("No VAT rate configured for " + countryCode);
        }
        return rate;
    }
}

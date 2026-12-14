package com.shop.billing;

import com.shop.billing.config.BillingProperties;
import java.time.Clock;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.boot.web.client.RestClientCustomizer;
import org.springframework.context.annotation.Bean;
import org.springframework.http.client.SimpleClientHttpRequestFactory;

/**
 * The billing service: issues invoices for paid orders and books them in the ledger.
 */
@SpringBootApplication
@EnableConfigurationProperties(BillingProperties.class)
public class BillingApplication {

    public static void main(String[] args) {
        SpringApplication.run(BillingApplication.class, args);
    }

    /** One clock for the whole service, so tests can fix the time. */
    @Bean
    public Clock clock() {
        return Clock.systemUTC();
    }

    /** Every outgoing HTTP call uses the timeout from the configuration. */
    @Bean
    public RestClientCustomizer timeouts(BillingProperties properties) {
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(properties.httpTimeout());
        factory.setReadTimeout(properties.httpTimeout());
        return builder -> builder.requestFactory(factory);
    }
}

package com.cardcampaign;

import java.time.Clock;
import java.time.ZoneId;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

/** One clock for the whole service, so tests can fix "today". */
@Configuration(proxyBeanMethods = false)
public class ClockConfig {

    /**
     * Campaign dates are Turkish calendar days: at 01:00 in Istanbul it is already the next
     * day, while UTC is still on the previous one.
     */
    public static final ZoneId TURKEY = ZoneId.of("Europe/Istanbul");

    @Bean
    Clock clock() {
        return Clock.system(TURKEY);
    }
}

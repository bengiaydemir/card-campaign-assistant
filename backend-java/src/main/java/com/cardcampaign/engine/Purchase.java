package com.cardcampaign.engine;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.Objects;

/**
 * What is being bought. Merchants and categories are database ids: names are for people, ids
 * are what the rules compare.
 *
 * @param categoryId always known: the merchant's category, or the one the user picked
 * @param merchantId null when the user only says where in general ("a market")
 */
public record Purchase(
        BigDecimal amount, LocalDate on, Channel channel, long categoryId, Long merchantId) {

    public Purchase {
        Objects.requireNonNull(amount, "amount");
        Objects.requireNonNull(on, "on");
        Objects.requireNonNull(channel, "channel");
        if (amount.signum() <= 0) {
            throw new IllegalArgumentException("a purchase amount must be positive");
        }
        if (channel == Channel.ANY) {
            throw new IllegalArgumentException("a purchase happens either online or in a store");
        }
    }

    /** The same purchase for another amount: what a near miss would earn. */
    public Purchase withAmount(BigDecimal newAmount) {
        return new Purchase(newAmount, on, channel, categoryId, merchantId);
    }
}

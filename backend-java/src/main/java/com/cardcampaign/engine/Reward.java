package com.cardcampaign.engine;

import java.math.BigDecimal;
import java.util.Objects;

/**
 * What a campaign's first step pays: computed one way, paid one way, worth {@code value}
 * (a percentage or TL, by {@code calc}).
 *
 * <p>The Python engine keeps these as three nullable fields and checks at runtime that they
 * come together. Here they are one value, so a half-defined reward cannot be built at all.
 */
public record Reward(RewardCalc calc, Payout payout, BigDecimal value) {

    public Reward {
        Objects.requireNonNull(calc, "calc");
        Objects.requireNonNull(payout, "payout");
        Objects.requireNonNull(value, "value");
        if (value.signum() <= 0) {
            throw new IllegalArgumentException("a reward value must be positive");
        }
    }

    public boolean paidInPoints() {
        return payout == Payout.POINTS;
    }
}

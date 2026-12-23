package com.cardcampaign.engine;

import java.math.BigDecimal;
import java.util.Objects;

/**
 * A higher step of a tiered campaign: spending {@code minSpend} earns {@code rewardValue},
 * {@code installments}, or both: the same kinds as its campaign. A missing benefit is null.
 */
public record Tier(BigDecimal minSpend, BigDecimal rewardValue, Integer installments) {

    public Tier {
        Objects.requireNonNull(minSpend, "minSpend");
    }

    public static Tier ofReward(BigDecimal minSpend, BigDecimal rewardValue) {
        return new Tier(minSpend, rewardValue, null);
    }

    public static Tier ofInstallments(BigDecimal minSpend, int installments) {
        return new Tier(minSpend, null, installments);
    }
}

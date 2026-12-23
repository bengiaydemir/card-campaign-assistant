package com.cardcampaign.recommendation;

import jakarta.persistence.Column;
import jakarta.persistence.Embeddable;
import java.math.BigDecimal;

/** A row of campaign_tiers: a higher step of a tiered campaign. */
@Embeddable
public class TierRow {

    @Column(name = "min_spend")
    private BigDecimal minSpend;

    @Column(name = "reward_value")
    private BigDecimal rewardValue;

    private Integer installments;

    /** For JPA only. */
    protected TierRow() {}

    public BigDecimal getMinSpend() {
        return minSpend;
    }

    public BigDecimal getRewardValue() {
        return rewardValue;
    }

    public Integer getInstallments() {
        return installments;
    }
}

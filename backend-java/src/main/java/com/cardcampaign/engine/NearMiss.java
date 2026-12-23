package com.cardcampaign.engine;

import java.math.BigDecimal;
import java.util.Objects;

/**
 * A campaign that a little more spending would unlock: its minimum, or the next step of a
 * tiered campaign that already applies (then it comes with an Offer for the same card).
 *
 * @param shortfall how much more to spend
 * @param reward the whole reward on a purchase of exactly that amount, not only the extra
 * @param installments the installments on a purchase of exactly that amount
 */
public record NearMiss(
        CampaignRule campaign,
        long cardId,
        BigDecimal shortfall,
        BigDecimal reward,
        Integer installments)
        implements Ranked {

    public NearMiss {
        Objects.requireNonNull(campaign, "campaign");
        Objects.requireNonNull(shortfall, "shortfall");
    }
}

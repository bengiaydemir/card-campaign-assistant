package com.cardcampaign.engine;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.Optional;
import java.util.OptionalInt;

/**
 * What a campaign gives for a purchase: a reward in TL, installments, or both.
 *
 * <p>Only call these for a campaign that applies ({@link Rules#check}): they do not check
 * again. A benefit the campaign does not give is an empty Optional, not null.
 */
public final class Rewards {

    private Rewards() {}

    /** The reward in TL, rounded to kuruş; empty for a campaign that only gives installments. */
    public static Optional<BigDecimal> reward(CampaignRule campaign, Purchase purchase) {
        Reward reward = campaign.reward();
        BigDecimal value = reached(campaign, purchase.amount()).rewardValue();
        if (reward == null || value == null) {
            return Optional.empty();
        }
        // movePointLeft(2) divides by 100 exactly: divide() would need a scale and a rounding
        // mode, and would throw on a result that does not terminate.
        BigDecimal amount = reward.calc() == RewardCalc.PERCENT
                ? purchase.amount().multiply(value).movePointLeft(2)
                : value;
        // The cap ("en fazla 150 TL") holds whatever the calculation.
        if (campaign.maxReward() != null) {
            amount = amount.min(campaign.maxReward());
        }
        // Rounded to kuruş, half up, as a statement shows it.
        return Optional.of(amount.setScale(2, RoundingMode.HALF_UP));
    }

    /** The installments at the cash price; empty for a campaign that gives none. */
    public static OptionalInt installments(CampaignRule campaign, Purchase purchase) {
        Integer installments = reached(campaign, purchase.amount()).installments();
        return installments == null ? OptionalInt.empty() : OptionalInt.of(installments);
    }

    /** The spending that reaches the next step of a tiered campaign; empty at the top. */
    public static Optional<BigDecimal> nextStep(CampaignRule campaign, BigDecimal amount) {
        return campaign.tiers().stream()
                .map(Tier::minSpend)
                .filter(minSpend -> minSpend.compareTo(amount) > 0)
                .findFirst();
    }

    /** The highest step the amount reaches; the campaign's own values are the first step. */
    private static Tier reached(CampaignRule campaign, BigDecimal amount) {
        Reward reward = campaign.reward();
        MinSpend minSpend = campaign.minSpend();
        Tier step = new Tier(
                minSpend == null ? BigDecimal.ZERO : minSpend.amount(),
                reward == null ? null : reward.value(),
                campaign.installments());
        for (Tier tier : campaign.tiers()) {
            if (amount.compareTo(tier.minSpend()) < 0) {
                break;
            }
            step = tier;
        }
        return step;
    }
}

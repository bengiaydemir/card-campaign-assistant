package com.cardcampaign.engine;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.List;
import java.util.Objects;
import java.util.Set;

/**
 * A campaign as the engine sees it: only what the rules and the result need.
 *
 * <p>Nullable components: exactly one of {@code merchantId} and {@code categoryId};
 * {@code reward} for a campaign that only gives installments; {@code minSpend},
 * {@code maxReward} and {@code installments} for none. The constructor checks again what the
 * database and the seed validation already guarantee, so no caller can break it silently.
 *
 * @param tiers the steps above the first one, lowest first
 * @param installments total installments at the cash price ("peşin 6 taksit")
 */
public record CampaignRule(
        long id,
        String bank,
        String title,
        Long merchantId,
        Long categoryId,
        Reward reward,
        MinSpend minSpend,
        BigDecimal maxReward,
        Channel channel,
        LocalDate startsAt,
        LocalDate endsAt,
        boolean requiresEnrollment,
        String sourceUrl,
        Set<Long> cardIds,
        List<Tier> tiers,
        Integer installments) {

    public CampaignRule {
        Objects.requireNonNull(bank, "bank");
        Objects.requireNonNull(title, "title");
        Objects.requireNonNull(channel, "channel");
        Objects.requireNonNull(startsAt, "startsAt");
        Objects.requireNonNull(endsAt, "endsAt");
        Objects.requireNonNull(sourceUrl, "sourceUrl");
        // Immutable copies: a caller that changes its own set or list later changes nothing here.
        cardIds = Set.copyOf(cardIds);
        tiers = List.copyOf(tiers);

        if ((merchantId == null) == (categoryId == null)) {
            throw new IllegalArgumentException("a campaign targets a merchant or a category");
        }
        if (reward == null && installments == null) {
            throw new IllegalArgumentException("a campaign gives a reward, installments or both");
        }
        checkTiers(reward, minSpend, installments, tiers);
    }

    private static void checkTiers(
            Reward reward, MinSpend minSpend, Integer installments, List<Tier> tiers) {
        if (tiers.isEmpty()) {
            return;
        }
        // Every step gives the same kinds of benefit: the engine reads a missing one as null.
        for (Tier tier : tiers) {
            if ((tier.rewardValue() == null) != (reward == null)
                    || (tier.installments() == null) != (installments == null)) {
                throw new IllegalArgumentException(
                        "a tier gives the same kinds of benefit as its campaign");
            }
        }
        // The reward walks up the steps and stops at the last one reached.
        if (minSpend == null) {
            throw new IllegalArgumentException(
                    "a tiered campaign needs a min spend: it is the first step");
        }
        BigDecimal previous = minSpend.amount();
        for (Tier tier : tiers) {
            // compareTo, not equals: BigDecimal equals also compares the scale (5000 vs 5000.00).
            if (tier.minSpend().compareTo(previous) <= 0) {
                throw new IllegalArgumentException("tiers must rise above min spend, lowest first");
            }
            previous = tier.minSpend();
        }
    }

    /**
     * The reward is not cash: it cannot be withdrawn, is spent only at member merchants and
     * expires. The user must be told so next to the TL amount.
     */
    public boolean paidInPoints() {
        return reward != null && reward.paidInPoints();
    }
}

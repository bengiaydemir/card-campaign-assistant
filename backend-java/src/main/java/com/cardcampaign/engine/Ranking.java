package com.cardcampaign.engine;

import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.List;
import java.util.SortedSet;
import java.util.TreeSet;

/**
 * Which of the user's cards earns the most on a purchase, best first, and which campaigns a
 * little more spending would unlock.
 */
public final class Ranking {

    /**
     * A campaign is worth suggesting when the missing amount is under this share of its
     * minimum: 500 TL more on a 2,500 TL purchase is a tip, 2,000 TL more is a different one.
     */
    static final BigDecimal NEAR_MISS_SHARE = new BigDecimal("0.25");

    /**
     * A reward first, the larger the better; on an equal reward, more installments, then the
     * payout closest to cash. Campaigns that only give installments follow, most first.
     *
     * <p>Installments are not turned into TL: that would need an interest rate the engine does
     * not know, so a reward and installments are compared only when the rewards are equal.
     */
    static final Comparator<Ranked> BEST_FIRST = Comparator
            // false before true: an item with a reward comes before one without.
            .comparing((Ranked item) -> item.reward() == null)
            .thenComparing(Ranked::reward, Comparator.nullsLast(Comparator.reverseOrder()))
            .thenComparing(
                    (Ranked item) -> item.installments() == null ? 0 : item.installments(),
                    Comparator.reverseOrder())
            .thenComparingInt(item -> payoutPreference(item.campaign()))
            // Ids last, only so that the same input always gives the same order.
            .thenComparingLong(item -> item.campaign().id())
            .thenComparingLong(Ranked::cardId);

    private Ranking() {}

    public static Recommendation recommend(
            Purchase purchase, Collection<CampaignRule> campaigns, Collection<Long> cardIds) {
        // Sorted and without duplicates, as Python's sorted(set(card_ids)).
        SortedSet<Long> cards = new TreeSet<>(cardIds);
        List<Offer> offers = new ArrayList<>();
        List<NearMiss> nearMisses = new ArrayList<>();
        for (CampaignRule campaign : campaigns) {
            for (long cardId : cards) {
                Check result = Rules.check(campaign, purchase, cardId);
                if (result.applies()) {
                    offers.add(new Offer(campaign, cardId,
                            Rewards.reward(campaign, purchase).orElse(null),
                            installmentsOrNull(campaign, purchase)));
                }
                NearMiss nearMiss = nearMiss(campaign, purchase, cardId, result);
                if (nearMiss != null) {
                    nearMisses.add(nearMiss);
                }
            }
        }
        offers.sort(BEST_FIRST);
        nearMisses.sort(BEST_FIRST);
        return new Recommendation(offers, nearMisses);
    }

    private static NearMiss nearMiss(
            CampaignRule campaign, Purchase purchase, long cardId, Check result) {
        BigDecimal target;
        if (result.applies()) {
            // Only the next step: two steps up is a different purchase.
            target = Rewards.nextStep(campaign, purchase.amount()).orElse(null);
        } else if (result.reason() == Reason.BELOW_MIN_SPEND) {
            // The minimum is checked last, so every other rule already passed.
            target = campaign.minSpend().amount();
        } else {
            return null;
        }
        if (target == null) {
            return null;
        }
        BigDecimal shortfall = target.subtract(purchase.amount());
        if (shortfall.compareTo(target.multiply(NEAR_MISS_SHARE)) >= 0) {
            return null;
        }
        Purchase atTarget = purchase.withAmount(target);
        return new NearMiss(campaign, cardId, shortfall,
                Rewards.reward(campaign, atTarget).orElse(null),
                installmentsOrNull(campaign, atTarget));
    }

    private static Integer installmentsOrNull(CampaignRule campaign, Purchase purchase) {
        var installments = Rewards.installments(campaign, purchase);
        return installments.isPresent() ? installments.getAsInt() : null;
    }

    /**
     * On an equal reward, the one closest to cash wins: a discount is taken off the price, a
     * cashback lands on the statement, points are spent only at member merchants and expire.
     * Explicit rather than the enum's declaration order, which nobody should have to keep in
     * step with this rule.
     */
    private static int payoutPreference(CampaignRule campaign) {
        if (campaign.reward() == null) {
            return 3; // no reward, no payout: only installments
        }
        return switch (campaign.reward().payout()) {
            case DISCOUNT -> 0;
            case CASHBACK -> 1;
            case POINTS -> 2;
        };
    }
}

package com.cardcampaign.engine;

import java.util.Objects;

/** Does a campaign apply to a purchase made with a given card? */
public final class Rules {

    private Rules() {}

    /**
     * A merchant campaign needs that merchant; a category campaign covers every merchant in
     * the category, and purchases where only the category is known.
     */
    public static boolean targets(CampaignRule campaign, Purchase purchase) {
        if (campaign.merchantId() != null) {
            // Objects.equals: the purchase's merchant may be null, and Long == Long compares
            // references, not values.
            return Objects.equals(campaign.merchantId(), purchase.merchantId());
        }
        return campaign.categoryId() == purchase.categoryId();
    }

    public static Check check(CampaignRule campaign, Purchase purchase, long cardId) {
        // Target first: a campaign for another merchant is not worth mentioning at all.
        if (!targets(campaign, purchase)) {
            return Check.fails(Reason.OTHER_TARGET);
        }
        // Both ends inclusive, as banks announce them ("1-31 December").
        if (purchase.on().isBefore(campaign.startsAt())) {
            return Check.fails(Reason.NOT_STARTED);
        }
        if (purchase.on().isAfter(campaign.endsAt())) {
            return Check.fails(Reason.ENDED);
        }
        if (campaign.channel() != Channel.ANY && campaign.channel() != purchase.channel()) {
            return Check.fails(Reason.OTHER_CHANNEL);
        }
        if (!campaign.cardIds().contains(cardId)) {
            return Check.fails(Reason.CARD_NOT_INCLUDED);
        }
        // A cumulative minimum ("toplamda") is also checked against this purchase alone: the
        // engine does not know earlier purchases yet, so it cannot promise more.
        MinSpend minSpend = campaign.minSpend();
        if (minSpend != null && purchase.amount().compareTo(minSpend.amount()) < 0) {
            return Check.belowMinSpend(minSpend.amount().subtract(purchase.amount()));
        }
        return Check.APPLIES;
    }
}

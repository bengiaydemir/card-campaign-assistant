package com.cardcampaign.recommendation;

import java.time.LocalDate;
import java.util.List;

/**
 * The Python API's response, field for field. Money is a string ("12.50"), so no client turns
 * it into a float; payout is the stored lower case value.
 */
public record RecommendationResponse(List<CampaignOffer> offers, List<NearMissOffer> nearMisses) {

    static final RecommendationResponse EMPTY = new RecommendationResponse(List.of(), List.of());

    /** A campaign paid with one of the cards. Reward and payout are null for installments only. */
    public record CampaignOffer(
            int campaignId,
            String bank,
            String title,
            long cardId,
            String reward,
            String payout,
            Integer installments,
            boolean paidInPoints,
            boolean requiresEnrollment,
            LocalDate endsAt,
            String sourceUrl) {}

    /** A campaign a little more spending would reach: what exactly that amount would earn. */
    public record NearMissOffer(
            int campaignId,
            String bank,
            String title,
            long cardId,
            String reward,
            String payout,
            Integer installments,
            boolean paidInPoints,
            boolean requiresEnrollment,
            LocalDate endsAt,
            String sourceUrl,
            String shortfall) {}
}

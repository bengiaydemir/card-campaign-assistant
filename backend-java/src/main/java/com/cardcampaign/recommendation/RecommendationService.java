package com.cardcampaign.recommendation;

import com.cardcampaign.engine.CampaignRule;
import com.cardcampaign.engine.MinSpend;
import com.cardcampaign.engine.NearMiss;
import com.cardcampaign.engine.Offer;
import com.cardcampaign.engine.Purchase;
import com.cardcampaign.engine.Ranking;
import com.cardcampaign.engine.Recommendation;
import com.cardcampaign.engine.Reward;
import com.cardcampaign.engine.Tier;
import com.cardcampaign.recommendation.RecommendationResponse.CampaignOffer;
import com.cardcampaign.recommendation.RecommendationResponse.NearMissOffer;
import java.math.BigDecimal;
import java.time.Clock;
import java.time.LocalDate;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.stream.Collectors;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Answer a recommendation request: load the campaigns that may match, let the engine rank the
 * cards, and shape the result for the API, as backend/app/services/recommendation.py does.
 */
@Service
public class RecommendationService {

    private final CampaignRepository campaigns;
    private final Clock clock;

    public RecommendationService(CampaignRepository campaigns, Clock clock) {
        this.campaigns = campaigns;
        this.clock = clock;
    }

    // Read-only: Hibernate skips dirty checking, and the transaction keeps the lazy cards and
    // tiers loadable while the entities are turned into engine rules.
    @Transactional(readOnly = true)
    public RecommendationResponse recommend(RecommendationRequest request) {
        Purchase purchase = purchase(request);
        Set<Long> cardIds = request.cardIds().stream().map(Integer::longValue).collect(Collectors.toSet());
        if (cardIds.isEmpty()) {
            return RecommendationResponse.EMPTY;
        }
        List<Campaign> found = request.merchantId() != null
                ? campaigns.forMerchant(request.merchantId(), (int) purchase.categoryId(), purchase.on())
                : campaigns.forCategory(request.categoryId(), purchase.on());
        Recommendation result = Ranking.recommend(
                purchase, found.stream().map(RecommendationService::toRule).toList(), cardIds);
        return new RecommendationResponse(
                result.offers().stream().map(RecommendationService::offer).toList(),
                result.nearMisses().stream().map(RecommendationService::nearMiss).toList());
    }

    private Purchase purchase(RecommendationRequest request) {
        long categoryId;
        if (request.merchantId() != null) {
            // The category always comes from the merchant's row, never from the client.
            categoryId = campaigns.categoryOfMerchant(request.merchantId())
                    .orElseThrow(UnknownMerchantException::new);
        } else {
            categoryId = request.categoryId();
        }
        LocalDate on = request.on() != null ? request.on() : LocalDate.now(clock);
        Long merchantId = request.merchantId() == null ? null : request.merchantId().longValue();
        return new Purchase(request.amount(), on, request.channel().engine(), categoryId, merchantId);
    }

    static CampaignRule toRule(Campaign campaign) {
        Reward reward = campaign.getRewardCalc() == null
                ? null
                : new Reward(campaign.getRewardCalc(), campaign.getPayout(), campaign.getRewardValue());
        MinSpend minSpend = campaign.getMinSpend() == null
                ? null
                : new MinSpend(campaign.getMinSpend(), campaign.getMinSpendPerTransaction());
        return new CampaignRule(
                campaign.getId(),
                campaign.getBank().getName(),
                campaign.getTitle(),
                campaign.getMerchantId() == null ? null : campaign.getMerchantId().longValue(),
                campaign.getCategoryId() == null ? null : campaign.getCategoryId().longValue(),
                reward,
                minSpend,
                campaign.getMaxReward(),
                campaign.getChannel(),
                campaign.getStartsAt(),
                campaign.getEndsAt(),
                campaign.isRequiresEnrollment(),
                campaign.getSourceUrl(),
                campaign.getCardIds().stream().map(Integer::longValue).collect(Collectors.toSet()),
                campaign.getTiers().stream()
                        .map(t -> new Tier(t.getMinSpend(), t.getRewardValue(), t.getInstallments()))
                        .toList(),
                campaign.getInstallments());
    }

    private static CampaignOffer offer(Offer offer) {
        CampaignRule c = offer.campaign();
        return new CampaignOffer((int) c.id(), c.bank(), c.title(), offer.cardId(),
                money(offer.reward()), payout(c), offer.installments(), c.paidInPoints(),
                c.requiresEnrollment(), c.endsAt(), c.sourceUrl());
    }

    private static NearMissOffer nearMiss(NearMiss miss) {
        CampaignRule c = miss.campaign();
        return new NearMissOffer((int) c.id(), c.bank(), c.title(), miss.cardId(),
                money(miss.reward()), payout(c), miss.installments(), c.paidInPoints(),
                c.requiresEnrollment(), c.endsAt(), c.sourceUrl(), money(miss.shortfall()));
    }

    private static String money(BigDecimal amount) {
        // toPlainString: never "1E+3", whatever the scale.
        return amount == null ? null : amount.toPlainString();
    }

    private static String payout(CampaignRule campaign) {
        return campaign.reward() == null
                ? null
                : campaign.reward().payout().name().toLowerCase(Locale.ROOT);
    }
}

package com.cardcampaign.engine;

import static com.cardcampaign.engine.Fixtures.DEBIT_CARD;
import static com.cardcampaign.engine.Fixtures.GOLD_CARD;
import static com.cardcampaign.engine.Fixtures.MARKET;
import static com.cardcampaign.engine.Fixtures.campaign;
import static com.cardcampaign.engine.Fixtures.installmentsOnly;
import static com.cardcampaign.engine.Fixtures.purchase;
import static com.cardcampaign.engine.Fixtures.tiered;
import static com.cardcampaign.engine.Fixtures.tl;
import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.groups.Tuple.tuple;

import java.util.List;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.junit.jupiter.params.provider.ValueSource;

/** Ported from test_engine_ranking.py. */
class RankingTest {

    private static Reward fixed(String value, Payout payout) {
        return new Reward(RewardCalc.FIXED, payout, tl(value));
    }

    private static Reward fixed(String value) {
        return fixed(value, Payout.POINTS);
    }

    private static Recommendation recommend(String amount, List<CampaignRule> campaigns,
            List<Long> cards) {
        return Ranking.recommend(purchase().amount(amount).build(), campaigns, cards);
    }

    private static List<Offer> offers(String amount, List<CampaignRule> campaigns) {
        return recommend(amount, campaigns, List.of(GOLD_CARD)).offers();
    }

    private static List<Long> campaignIds(List<? extends Ranked> found) {
        return found.stream().map(item -> item.campaign().id()).toList();
    }

    @Test
    void higherRewardComesFirst() {
        CampaignRule small = campaign().id(1).reward(fixed("100")).maxReward(null).build();
        CampaignRule large = campaign().id(2).reward(fixed("300")).maxReward(null).build();

        List<Offer> found = offers("3000", List.of(small, large));

        assertThat(found)
                .extracting(o -> o.campaign().id(), Offer::cardId, Offer::reward)
                .containsExactly(tuple(2L, GOLD_CARD, tl("300.00")),
                        tuple(1L, GOLD_CARD, tl("100.00")));
    }

    @Test
    void percentAndFixedAreComparedInTl() {
        // 10% of 3,000 is 300 TL: more than a fixed 250 TL.
        CampaignRule fixed = campaign().id(1).reward(fixed("250")).maxReward(null).build();
        CampaignRule percent = campaign().id(2)
                .reward(new Reward(RewardCalc.PERCENT, Payout.POINTS, tl("10")))
                .maxReward(null)
                .build();

        assertThat(campaignIds(offers("3000", List.of(fixed, percent)))).containsExactly(2L, 1L);
    }

    @Test
    void equalRewardPrefersDiscountThenCashbackThenPoints() {
        CampaignRule points = campaign().id(1).reward(fixed("300", Payout.POINTS)).build();
        CampaignRule cashback = campaign().id(2).reward(fixed("300", Payout.CASHBACK)).build();
        CampaignRule discount = campaign().id(3).reward(fixed("300", Payout.DISCOUNT)).build();

        List<Offer> found = offers("3000", List.of(points, cashback, discount));

        assertThat(found)
                .extracting(o -> o.campaign().reward().payout())
                .containsExactly(Payout.DISCOUNT, Payout.CASHBACK, Payout.POINTS);
    }

    @Test
    void campaignsThatDoNotApplyAreLeftOut() {
        CampaignRule elsewhere = campaign().id(1).merchantId(MARKET).build();
        CampaignRule otherCard = campaign().id(2).cardIds(DEBIT_CARD).build();
        CampaignRule applies = campaign().id(3).build();

        assertThat(campaignIds(offers("3000", List.of(elsewhere, otherCard, applies))))
                .containsExactly(3L);
    }

    @Test
    void oneOfferPerCardTheCampaignCovers() {
        CampaignRule rule = campaign().cardIds(GOLD_CARD, DEBIT_CARD).build();

        Recommendation result =
                recommend("3000", List.of(rule), List.of(DEBIT_CARD, GOLD_CARD, GOLD_CARD));

        assertThat(result.offers()).extracting(Offer::cardId).containsExactly(GOLD_CARD, DEBIT_CARD);
    }

    @Test
    void nothingApplies() {
        Recommendation empty = new Recommendation(List.of(), List.of());

        assertThat(recommend("3000", List.of(), List.of(GOLD_CARD))).isEqualTo(empty);
        assertThat(recommend("3000", List.of(campaign().build()), List.of())).isEqualTo(empty);
    }

    @Test
    void nearMissSaysHowMuchMoreAndWhatItEarns() {
        // 10% up to 400 TL, from 2,500 TL: at 2,000 TL it does not apply yet.
        CampaignRule rule = campaign()
                .reward(new Reward(RewardCalc.PERCENT, Payout.POINTS, tl("10")))
                .maxReward(tl("400"))
                .build();

        Recommendation result = recommend("2000", List.of(rule), List.of(GOLD_CARD));

        assertThat(result.offers()).isEmpty();
        assertThat(result.nearMisses())
                .containsExactly(new NearMiss(rule, GOLD_CARD, tl("500"), tl("250.00"), null));
    }

    @ParameterizedTest(name = "{0} TL -> suggested: {1}")
    @CsvSource({
        // The minimum is 2,500 TL, so a quarter of it is 625 TL.
        "1875.01, true",  // just under a quarter short
        "1875,    false", // exactly a quarter short
        "1000,    false", // far below
    })
    void nearMissOnlyWhenLessThanAQuarterShort(String amount, boolean suggested) {
        Recommendation result = recommend(amount, List.of(campaign().build()), List.of(GOLD_CARD));

        assertThat(result.nearMisses().isEmpty()).isEqualTo(!suggested);
    }

    @Test
    void nearMissNeedsEveryOtherRuleToPass() {
        // Short of the minimum, but only online: spending more in the store would not help.
        CampaignRule rule = campaign().channel(Channel.ONLINE).build();

        assertThat(recommend("2400", List.of(rule), List.of(GOLD_CARD)).nearMisses()).isEmpty();
    }

    @Test
    void nearMissesAreBestFirst() {
        CampaignRule small = campaign().id(1).reward(fixed("100")).maxReward(null).build();
        CampaignRule large = campaign().id(2).reward(fixed("300")).maxReward(null).build();

        Recommendation result = recommend("2400", List.of(small, large), List.of(GOLD_CARD));

        assertThat(campaignIds(result.nearMisses())).containsExactly(2L, 1L);
    }

    // ------------------------------------------------------------------------------ tiers

    @Test
    void tieredCampaignOffersTheStepReachedAndSuggestsTheNext() {
        // Mavi-shaped: 300 TL from 3,000 TL, 500 TL from 5,000 TL. At 4,500 TL the second step
        // is 500 TL away, under a quarter of 5,000 TL.
        CampaignRule rule = tiered().build();

        Recommendation result = recommend("4500", List.of(rule), List.of(GOLD_CARD));

        assertThat(result.offers()).containsExactly(new Offer(rule, GOLD_CARD, tl("300.00"), null));
        assertThat(result.nearMisses())
                .containsExactly(new NearMiss(rule, GOLD_CARD, tl("500"), tl("500.00"), null));
    }

    @ParameterizedTest(name = "{0} TL")
    @ValueSource(strings = {
        "3750", // exactly a quarter short
        "5000", // top step reached
    })
    void nextStepIsNotSuggested(String amount) {
        Recommendation result = recommend(amount, List.of(tiered().build()), List.of(GOLD_CARD));

        assertThat(result.offers()).hasSize(1);
        assertThat(result.nearMisses()).isEmpty();
    }

    @Test
    void belowATieredMinimumTheFirstStepIsSuggested() {
        CampaignRule rule = tiered().build();

        Recommendation result = recommend("2700", List.of(rule), List.of(GOLD_CARD));

        assertThat(result.offers()).isEmpty();
        assertThat(result.nearMisses())
                .containsExactly(new NearMiss(rule, GOLD_CARD, tl("300"), tl("300.00"), null));
    }

    // ----------------------------------------------------------------------- installments

    @Test
    void installmentsOnlyOfferCarriesTheStepReached() {
        CampaignRule rule = installmentsOnly().build();

        assertThat(offers("3500", List.of(rule)))
                .containsExactly(new Offer(rule, GOLD_CARD, null, 3));
    }

    @Test
    void anyRewardComesBeforeInstallmentsOnly() {
        // Installments are not turned into TL, so even a small reward is listed first.
        CampaignRule smallReward = campaign().id(1).reward(fixed("50")).maxReward(null).build();
        CampaignRule sixInstallments = installmentsOnly().id(2).installments(6).tiers().build();

        assertThat(campaignIds(offers("3000", List.of(sixInstallments, smallReward))))
                .containsExactly(1L, 2L);
    }

    @Test
    void moreInstallmentsComeFirst() {
        CampaignRule three = installmentsOnly().id(1).installments(3).tiers().build();
        CampaignRule six = installmentsOnly().id(2).installments(6).tiers().build();

        assertThat(offers("3000", List.of(three, six)))
                .extracting(Offer::installments)
                .containsExactly(6, 3);
    }

    @Test
    void equalRewardPrefersMoreInstallmentsOverPayout() {
        // Points with installments beat a discount without: the reward is the same.
        CampaignRule pointsAndInstallments =
                campaign().id(1).reward(fixed("300", Payout.POINTS)).installments(3).build();
        CampaignRule discount = campaign().id(2).reward(fixed("300", Payout.DISCOUNT)).build();

        assertThat(campaignIds(offers("3000", List.of(discount, pointsAndInstallments))))
                .containsExactly(1L, 2L);
    }

    @Test
    void equalRewardsAtDifferentScalesTieOnTheReward() {
        // 300 and 300.00 are the same reward: the payout decides, not the scale.
        CampaignRule points = campaign().id(1).reward(fixed("300.00", Payout.POINTS)).build();
        CampaignRule discount = campaign().id(2).reward(fixed("300", Payout.DISCOUNT)).build();

        assertThat(campaignIds(offers("3000", List.of(points, discount))))
                .containsExactly(2L, 1L);
    }

    @Test
    void nextInstallmentStepIsSuggested() {
        // At 5,000 TL the 6-installment step is 1,000 TL away, under a quarter of 6,000 TL.
        CampaignRule rule = installmentsOnly().build();

        Recommendation result = recommend("5000", List.of(rule), List.of(GOLD_CARD));

        assertThat(result.offers()).containsExactly(new Offer(rule, GOLD_CARD, null, 3));
        assertThat(result.nearMisses())
                .containsExactly(new NearMiss(rule, GOLD_CARD, tl("1000"), null, 6));
    }
}

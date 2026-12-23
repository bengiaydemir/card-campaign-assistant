package com.cardcampaign.engine;

import static com.cardcampaign.engine.Fixtures.campaign;
import static com.cardcampaign.engine.Fixtures.installmentsOnly;
import static com.cardcampaign.engine.Fixtures.purchase;
import static com.cardcampaign.engine.Fixtures.tiered;
import static com.cardcampaign.engine.Fixtures.tl;
import static org.assertj.core.api.Assertions.assertThat;

import java.math.BigDecimal;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

/** Ported from test_engine_reward.py. */
class RewardsTest {

    private static Reward percent(String value) {
        return new Reward(RewardCalc.PERCENT, Payout.POINTS, tl(value));
    }

    @Test
    void fixedRewardIsTheValue() {
        // 300.00 exactly, scale included: what the API will send as "300.00".
        assertThat(Rewards.reward(campaign().build(), purchase().build())).contains(tl("300.00"));
    }

    @ParameterizedTest(name = "{0} TL, cap {1} -> {2}")
    @CsvSource(nullValues = "none", value = {
        "1000,   none, 100.00", // 10% of 1,000
        "2000,   150,  150.00", // 200 capped at 150
        "1000,   150,  100.00", // under the cap
        "123.45, none, 12.35",  // 12.345 rounds half up
    })
    void percentReward(String amount, String maxReward, String expected) {
        CampaignRule rule = campaign()
                .reward(percent("10"))
                .maxReward(maxReward == null ? null : tl(maxReward))
                .minSpend(null)
                .build();

        assertThat(Rewards.reward(rule, purchase().amount(amount).build())).contains(tl(expected));
    }

    // ------------------------------------------------------------------------------ tiers

    @ParameterizedTest(name = "{0} TL -> {1}")
    @CsvSource({
        "3000,    300.00", // first step
        "4999.99, 300.00", // just under the second
        "5000,    500.00", // second step
        "20000,   500.00", // far above the top
    })
    void tieredRewardIsTheHighestStepReached(String amount, String expected) {
        assertThat(Rewards.reward(tiered().build(), purchase().amount(amount).build()))
                .contains(tl(expected));
    }

    @Test
    void percentTiersAreRatesAndKeepTheCap() {
        // 5% from 1,000 TL, 10% from 4,000 TL, never more than 300 TL.
        CampaignRule rule = campaign()
                .reward(percent("5"))
                .minSpend(tl("1000"))
                .maxReward(tl("300"))
                .tiers(Tier.ofReward(tl("4000"), tl("10")))
                .build();

        assertThat(Rewards.reward(rule, purchase().amount("2000").build())).contains(tl("100.00"));
        assertThat(Rewards.reward(rule, purchase().amount("4000").build())).contains(tl("300.00"));
    }

    @ParameterizedTest(name = "{0} TL -> {1}")
    @CsvSource(nullValues = "none", value = {
        "2000, 5000", // below the first step
        "3000, 5000", // on the first step
        "5000, none", // on the top
    })
    void nextStep(String amount, String expected) {
        var found = Rewards.nextStep(tiered().build(), tl(amount));

        if (expected == null) {
            assertThat(found).isEmpty();
        } else {
            assertThat(found).hasValueSatisfying(
                    step -> assertThat(step).isEqualByComparingTo(expected));
        }
    }

    @ParameterizedTest(name = "{0} TL -> {1} installments")
    @CsvSource({
        "1500,    2", // first step
        "2999.99, 2", // just below the second
        "3000,    3", // second step
        "10000,   6", // above the top
    })
    void installmentsAreTheHighestStepReached(String amount, int expected) {
        assertThat(Rewards.installments(installmentsOnly().build(), purchase().amount(amount).build()))
                .hasValue(expected);
    }

    @Test
    void installmentsOnlyCampaignHasNoReward() {
        assertThat(Rewards.reward(installmentsOnly().build(), purchase().build())).isEmpty();
    }

    @Test
    void rewardCampaignHasNoInstallments() {
        assertThat(Rewards.installments(campaign().build(), purchase().build())).isEmpty();
    }

    @Test
    void rewardAndInstallmentsComeTogether() {
        CampaignRule rule = campaign().installments(3).build();

        assertThat(Rewards.reward(rule, purchase().build())).contains(tl("300.00"));
        assertThat(Rewards.installments(rule, purchase().build())).hasValue(3);
    }

    @Test
    void campaignWithoutTiersHasNoNextStep() {
        assertThat(Rewards.nextStep(campaign().build(), new BigDecimal("100"))).isEmpty();
    }
}

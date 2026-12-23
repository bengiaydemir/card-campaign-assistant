package com.cardcampaign.engine;

import static com.cardcampaign.engine.Fixtures.campaign;
import static com.cardcampaign.engine.Fixtures.installmentsOnly;
import static com.cardcampaign.engine.Fixtures.purchase;
import static com.cardcampaign.engine.Fixtures.tiered;
import static com.cardcampaign.engine.Fixtures.tl;
import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatIllegalArgumentException;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.util.HashSet;
import java.util.Set;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

/** The checks the records make on construction: the invalid cases of test_engine_rules.py. */
class TypesTest {

    @ParameterizedTest(name = "amount {0}")
    @ValueSource(strings = {"0", "-1"})
    void purchaseAmountMustBePositive(String amount) {
        assertThatIllegalArgumentException()
                .isThrownBy(() -> purchase().amount(amount).build())
                .withMessageContaining("must be positive");
    }

    @Test
    void purchaseHappensOnlineOrInAStore() {
        assertThatIllegalArgumentException()
                .isThrownBy(() -> purchase().channel(Channel.ANY).build())
                .withMessageContaining("online or in a store");
    }

    @Test
    void tieredCampaignNeedsAFirstStep() {
        assertThatIllegalArgumentException()
                .isThrownBy(() -> tiered().minSpend(null).build())
                .withMessageContaining("needs a min spend");
    }

    @Test
    void tierMustRiseAboveTheFirstStep() {
        assertThatIllegalArgumentException()
                .isThrownBy(() -> tiered().minSpend(tl("5000")).build())
                .withMessageContaining("must rise");
    }

    @Test
    void tiersMustBeInOrder() {
        assertThatIllegalArgumentException()
                .isThrownBy(() -> tiered()
                        .tiers(Tier.ofReward(tl("7000"), tl("700")),
                                Tier.ofReward(tl("5000"), tl("500")))
                        .build())
                .withMessageContaining("must rise");
    }

    @Test
    void tierRiseIsComparedByValueNotScale() {
        // 3000.00 equals 3000 in value: BigDecimal.equals would say they differ.
        assertThatIllegalArgumentException()
                .isThrownBy(() -> tiered().tiers(Tier.ofReward(tl("3000.00"), tl("500"))).build())
                .withMessageContaining("must rise");
    }

    @Test
    void rewardTierCannotAddInstallments() {
        assertThatIllegalArgumentException()
                .isThrownBy(() -> tiered().tiers(new Tier(tl("5000"), tl("500"), 6)).build())
                .withMessageContaining("same kinds of benefit");
    }

    @Test
    void tierMustGiveSomething() {
        assertThatIllegalArgumentException()
                .isThrownBy(() -> tiered().tiers(new Tier(tl("5000"), null, null)).build())
                .withMessageContaining("same kinds of benefit");
    }

    @Test
    void campaignGivesARewardInstallmentsOrBoth() {
        assertThatIllegalArgumentException()
                .isThrownBy(() -> campaign().reward(null).build())
                .withMessageContaining("a reward, installments or both");
    }

    @Test
    void rewardNeedsItsCalcPayoutAndValue() {
        // In Python a runtime check; here the record cannot be built half-defined.
        assertThatThrownBy(() -> new Reward(RewardCalc.FIXED, null, tl("300")))
                .isInstanceOf(NullPointerException.class)
                .hasMessage("payout");
    }

    @Test
    void campaignTargetsExactlyOneOfMerchantAndCategory() {
        assertThatIllegalArgumentException()
                .isThrownBy(() -> campaign().categoryId(Fixtures.CLOTHING).build())
                .withMessageContaining("a merchant or a category");
        assertThatIllegalArgumentException()
                .isThrownBy(() -> campaign().merchantId(null).build())
                .withMessageContaining("a merchant or a category");
    }

    @Test
    void installmentsOnlyCampaignIsValidAndNotPaidInPoints() {
        CampaignRule amazon = installmentsOnly().build();

        assertThat(amazon.tiers()).hasSize(2);
        assertThat(amazon.paidInPoints()).isFalse();
        assertThat(campaign().build().paidInPoints()).isTrue();
    }

    @Test
    void campaignKeepsItsOwnCopyOfTheCards() {
        Set<Long> cards = new HashSet<>(Set.of(Fixtures.GOLD_CARD));
        CampaignRule rule = campaign().build();
        CampaignRule copy = new CampaignRule(rule.id(), rule.bank(), rule.title(),
                rule.merchantId(), rule.categoryId(), rule.reward(), rule.minSpend(),
                rule.maxReward(), rule.channel(), rule.startsAt(), rule.endsAt(),
                rule.requiresEnrollment(), rule.sourceUrl(), cards, rule.tiers(),
                rule.installments());

        cards.add(Fixtures.DEBIT_CARD);

        assertThat(copy.cardIds()).containsExactly(Fixtures.GOLD_CARD);
        assertThatThrownBy(() -> copy.cardIds().add(Fixtures.DEBIT_CARD))
                .isInstanceOf(UnsupportedOperationException.class);
    }
}

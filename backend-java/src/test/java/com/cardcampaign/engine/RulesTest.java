package com.cardcampaign.engine;

import static com.cardcampaign.engine.Fixtures.CLOTHING;
import static com.cardcampaign.engine.Fixtures.DEBIT_CARD;
import static com.cardcampaign.engine.Fixtures.GOLD_CARD;
import static com.cardcampaign.engine.Fixtures.GROCERIES;
import static com.cardcampaign.engine.Fixtures.MARKET;
import static com.cardcampaign.engine.Fixtures.campaign;
import static com.cardcampaign.engine.Fixtures.purchase;
import static com.cardcampaign.engine.Fixtures.tl;
import static org.assertj.core.api.Assertions.assertThat;

import com.cardcampaign.engine.Fixtures.CampaignBuilder;
import com.cardcampaign.engine.Fixtures.PurchaseBuilder;
import java.time.LocalDate;
import java.util.stream.Stream;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.Arguments;
import org.junit.jupiter.params.provider.MethodSource;

/** Ported from test_engine_rules.py. */
class RulesTest {

    @Test
    void matchingPurchaseApplies() {
        Check result = Rules.check(campaign().build(), purchase().build(), GOLD_CARD);

        assertThat(result).isEqualTo(Check.APPLIES);
        assertThat(result.applies()).isTrue();
    }

    static Stream<Arguments> doesNotApply() {
        return Stream.of(
                Arguments.argumentSet("other merchant",
                        campaign(), purchase().merchantId(MARKET), GOLD_CARD, Reason.OTHER_TARGET),
                Arguments.argumentSet("merchant unknown",
                        campaign(), purchase().merchantId(null), GOLD_CARD, Reason.OTHER_TARGET),
                Arguments.argumentSet("other category",
                        campaign().merchantId(null).categoryId(GROCERIES), purchase(), GOLD_CARD,
                        Reason.OTHER_TARGET),
                Arguments.argumentSet("day before",
                        campaign(), purchase().on(LocalDate.of(2026, 11, 30)), GOLD_CARD,
                        Reason.NOT_STARTED),
                Arguments.argumentSet("day after",
                        campaign(), purchase().on(LocalDate.of(2027, 1, 1)), GOLD_CARD,
                        Reason.ENDED),
                Arguments.argumentSet("online only",
                        campaign().channel(Channel.ONLINE), purchase(), GOLD_CARD,
                        Reason.OTHER_CHANNEL),
                Arguments.argumentSet("in store only",
                        campaign().channel(Channel.IN_STORE), purchase().channel(Channel.ONLINE),
                        GOLD_CARD, Reason.OTHER_CHANNEL),
                Arguments.argumentSet("card excluded",
                        campaign(), purchase(), DEBIT_CARD, Reason.CARD_NOT_INCLUDED),
                Arguments.argumentSet("just below",
                        campaign(), purchase().amount("2499.99"), GOLD_CARD,
                        Reason.BELOW_MIN_SPEND));
    }

    @ParameterizedTest
    @MethodSource
    void doesNotApply(
            CampaignBuilder campaign, PurchaseBuilder purchase, long card, Reason expected) {
        Check result = Rules.check(campaign.build(), purchase.build(), card);

        assertThat(result.reason()).isEqualTo(expected);
        assertThat(result.applies()).isFalse();
    }

    static Stream<Arguments> applies() {
        return Stream.of(
                Arguments.argumentSet("first day",
                        campaign(), purchase().on(LocalDate.of(2026, 12, 1))),
                Arguments.argumentSet("last day",
                        campaign(), purchase().on(LocalDate.of(2026, 12, 31))),
                Arguments.argumentSet("exactly min spend", campaign(), purchase().amount("2500")),
                Arguments.argumentSet("same min spend at another scale",
                        campaign(), purchase().amount("2500.00")),
                Arguments.argumentSet("no minimum", campaign().minSpend(null), purchase()),
                Arguments.argumentSet("online",
                        campaign().channel(Channel.ONLINE), purchase().channel(Channel.ONLINE)),
                // A category campaign covers every merchant in it...
                Arguments.argumentSet("category",
                        campaign().merchantId(null).categoryId(CLOTHING), purchase()),
                // ...and purchases where only the category is known.
                Arguments.argumentSet("category, merchant unknown",
                        campaign().merchantId(null).categoryId(CLOTHING),
                        purchase().merchantId(null)),
                // Ids above 127 are separate Long objects: compared by value, not reference.
                Arguments.argumentSet("large merchant id",
                        campaign().merchantId(100_000L), purchase().merchantId(100_000L)));
    }

    @ParameterizedTest
    @MethodSource
    void applies(CampaignBuilder campaign, PurchaseBuilder purchase) {
        assertThat(Rules.check(campaign.build(), purchase.build(), GOLD_CARD))
                .isEqualTo(Check.APPLIES);
    }

    @Test
    void shortfallSaysHowMuchMoreToSpend() {
        Check result =
                Rules.check(campaign().build(), purchase().amount("2000").build(), GOLD_CARD);

        assertThat(result.reason()).isEqualTo(Reason.BELOW_MIN_SPEND);
        assertThat(result.shortfall()).isEqualByComparingTo("500");
    }

    @Test
    void cumulativeMinimumIsCheckedAgainstThisPurchase() {
        // "Toplamda 3.000 TL": earlier purchases are not known yet, so this one alone counts.
        CampaignRule rule = campaign().cumulativeMinSpend(tl("3000")).build();

        Check result = Rules.check(rule, purchase().amount("1000").build(), GOLD_CARD);

        assertThat(result.reason()).isEqualTo(Reason.BELOW_MIN_SPEND);
        assertThat(result.shortfall()).isEqualByComparingTo("2000");
    }

    @Test
    void otherTargetIsReportedBeforeEverythingElse() {
        // Wrong merchant, wrong date, wrong card: the target decides whether it is worth showing.
        CampaignRule rule = campaign().endsAt(LocalDate.of(2026, 12, 2)).build();

        Check result = Rules.check(rule, purchase().merchantId(MARKET).build(), DEBIT_CARD);

        assertThat(result.reason()).isEqualTo(Reason.OTHER_TARGET);
    }
}

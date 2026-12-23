package com.cardcampaign.recommendation;

import static org.assertj.core.api.Assertions.assertThat;

import com.cardcampaign.PostgresContainer;
import jakarta.persistence.EntityManagerFactory;
import java.time.Clock;
import java.time.Instant;
import java.time.ZoneId;
import org.hibernate.SessionFactory;
import org.hibernate.stat.Statistics;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Import;
import org.springframework.context.annotation.Primary;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.assertj.MockMvcTester;
import org.springframework.test.web.servlet.assertj.MvcTestResult;

/** POST /api/v1/recommendations against the campaigns in test-data.sql. */
@SpringBootTest(properties = {
    "DB_READER_PASSWORD=unused-the-container-sets-it",
    "spring.jpa.properties.hibernate.generate_statistics=true",
})
@AutoConfigureMockMvc
@Import({PostgresContainer.class, RecommendationApiTest.FixedClock.class})
class RecommendationApiTest {

    /**
     * "Today" is 1 December 2026 in Istanbul, while UTC is still on 30 November: the day the
     * December campaigns start and the November one has ended.
     */
    @TestConfiguration(proxyBeanMethods = false)
    static class FixedClock {
        @Bean
        @Primary
        Clock fixedClock() {
            return Clock.fixed(Instant.parse("2026-11-30T21:30:00Z"), ZoneId.of("Europe/Istanbul"));
        }
    }

    @Autowired
    MockMvcTester mvc;

    @Autowired
    EntityManagerFactory entityManagerFactory;

    private MvcTestResult post(String json) {
        return mvc.post().uri("/api/v1/recommendations")
                .contentType(MediaType.APPLICATION_JSON)
                .content(json)
                .exchange();
    }

    @Test
    void bestOfferFirstAndTheNextStepAsANearMiss() {
        // Mavi in store for 4,000 TL with all three cards: the Mavi campaign pays 300 TL in
        // points (World); the clothing campaign 10% = 400 TL, capped at 150 TL (both Akbank
        // cards). The 500 TL step is 1,000 TL away, under a quarter of 5,000 TL.
        var result = post("""
                {"amount": "4000", "channel": "in_store", "merchant_id": 20,
                 "card_ids": [10, 11, 12], "on": "2026-12-15"}""");

        assertThat(result).hasStatusOk().bodyJson().isStrictlyEqualTo("""
                {"offers": [
                  {"campaign_id": 100, "bank": "Yapı Kredi", "title": "Mavi'de 500 TL'ye varan puan",
                   "card_id": 10, "reward": "300.00", "payout": "points", "installments": null,
                   "paid_in_points": true, "requires_enrollment": true, "ends_at": "2026-12-31",
                   "source_url": "https://example.com/mavi"},
                  {"campaign_id": 101, "bank": "Akbank", "title": "Giyimde %10 nakit iade",
                   "card_id": 11, "reward": "150.00", "payout": "cashback", "installments": null,
                   "paid_in_points": false, "requires_enrollment": false, "ends_at": "2026-12-31",
                   "source_url": "https://example.com/giyim"},
                  {"campaign_id": 101, "bank": "Akbank", "title": "Giyimde %10 nakit iade",
                   "card_id": 12, "reward": "150.00", "payout": "cashback", "installments": null,
                   "paid_in_points": false, "requires_enrollment": false, "ends_at": "2026-12-31",
                   "source_url": "https://example.com/giyim"}],
                 "near_misses": [
                  {"campaign_id": 100, "bank": "Yapı Kredi", "title": "Mavi'de 500 TL'ye varan puan",
                   "card_id": 10, "reward": "500.00", "payout": "points", "installments": null,
                   "paid_in_points": true, "requires_enrollment": true, "ends_at": "2026-12-31",
                   "source_url": "https://example.com/mavi", "shortfall": "1000.00"}]}""");
    }

    @Test
    void installmentsOnlyCampaignAndItsNextStep() {
        var result = post("""
                {"amount": "5000", "channel": "online", "merchant_id": 21, "card_ids": [11],
                 "on": "2026-12-20"}""");

        var body = assertThat(result).hasStatusOk().bodyJson();
        body.extractingPath("$.offers[0].installments").isEqualTo(3);
        body.extractingPath("$.offers[0].reward").isNull();
        body.extractingPath("$.offers[0].payout").isNull();
        body.extractingPath("$.near_misses[0].installments").isEqualTo(6);
        body.extractingPath("$.near_misses[0].shortfall").isEqualTo("1000.00");
    }

    @Test
    void categoryOnlyPurchaseFindsCategoryCampaigns() {
        var result = post("""
                {"amount": "1000", "channel": "in_store", "category_id": 2, "card_ids": [11]}""");

        var body = assertThat(result).hasStatusOk().bodyJson();
        body.extractingPath("$.offers.length()").isEqualTo(1);
        body.extractingPath("$.offers[0].campaign_id").isEqualTo(101);
        body.extractingPath("$.offers[0].reward").isEqualTo("100.00");
    }

    @Test
    void endedCampaignIsLeftOut() {
        // On 30 November the November campaign runs and the December ones do not.
        var november = post("""
                {"amount": "4000", "channel": "in_store", "merchant_id": 20, "card_ids": [10],
                 "on": "2026-11-30"}""");

        assertThat(november).hasStatusOk().bodyJson()
                .extractingPath("$.offers[*].campaign_id").asArray().containsExactly(103);
    }

    @Test
    void noCardsNoOffers() {
        assertThat(post("""
                {"amount": "4000", "channel": "in_store", "merchant_id": 20, "card_ids": []}"""))
                .hasStatusOk().bodyJson()
                .isStrictlyEqualTo("""
                        {"offers": [], "near_misses": []}""");
    }

    @Test
    void omittedDateIsTodayInTurkey() {
        // In UTC it is still 30 November, which would find the November campaign (103).
        assertThat(post("""
                {"amount": "4000", "channel": "in_store", "merchant_id": 20, "card_ids": [10]}"""))
                .hasStatusOk().bodyJson()
                .extractingPath("$.offers[*].campaign_id").asArray().containsExactly(100);
    }

    @Test
    void queriesDoNotGrowWithTheCampaigns() {
        // The merchant's category, the campaigns with their banks, then every campaign's cards
        // in one query and every campaign's tiers in another: four, however many campaigns
        // match. Without batch fetching it would be two more per campaign (N+1).
        Statistics statistics = entityManagerFactory.unwrap(SessionFactory.class).getStatistics();
        statistics.clear();

        assertThat(post("""
                {"amount": "4000", "channel": "in_store", "merchant_id": 20,
                 "card_ids": [10, 11, 12], "on": "2026-12-15"}""")).hasStatusOk();

        assertThat(statistics.getPrepareStatementCount()).isEqualTo(4);
    }

    // ------------------------------------------------------------------------- errors

    @Test
    void unknownMerchantIsAFieldError() {
        assertThat(post("""
                {"amount": "4000", "channel": "in_store", "merchant_id": 999, "card_ids": [10]}"""))
                .hasStatus(422).bodyJson()
                .isStrictlyEqualTo("""
                        {"detail": [{"type": "unknown_merchant", "loc": ["body", "merchant_id"],
                                     "msg": "unknown merchant"}]}""");
    }

    @Test
    void merchantAndCategoryTogetherAreRefused() {
        assertThat(post("""
                {"amount": "4000", "channel": "in_store", "merchant_id": 20, "category_id": 2,
                 "card_ids": [10]}"""))
                .hasStatus(422).bodyJson()
                .isStrictlyEqualTo("""
                        {"detail": [{"type": "exactly_one_target", "loc": ["body"],
                                     "msg": "give exactly one of merchant_id or category_id"}]}""");
    }

    @Test
    void invalidAmountNamesTheFieldButNotTheValue() {
        var result = post("""
                {"amount": "-123456", "channel": "in_store", "merchant_id": 20, "card_ids": [10]}""");

        assertThat(result).hasStatus(422).bodyJson()
                .isStrictlyEqualTo("""
                        {"detail": [{"type": "positive", "loc": ["body", "amount"],
                                     "msg": "must be greater than 0"}]}""");
        assertThat(result).bodyText().doesNotContain("123456");
    }

    @Test
    void aListItemIsReportedByItsIndex() {
        assertThat(post("""
                {"amount": "4000", "channel": "in_store", "merchant_id": 20, "card_ids": [10, -1]}"""))
                .hasStatus(422).bodyJson()
                .extractingPath("$.detail[0].loc").asArray().containsExactly("body", "card_ids", 1);
    }

    @Test
    void moreThanAWalletOfCardsIsRefused() {
        String cards = java.util.stream.IntStream.rangeClosed(1, 21)
                .mapToObj(Integer::toString).collect(java.util.stream.Collectors.joining(","));

        assertThat(post("""
                {"amount": "4000", "channel": "in_store", "merchant_id": 20, "card_ids": [%s]}"""
                .formatted(cards)))
                .hasStatus(422).bodyJson()
                .extractingPath("$.detail[0].type").isEqualTo("size");
    }

    @ParameterizedTest
    @ValueSource(strings = {
        // "any" describes campaigns only.
        """
        {"amount": "4000", "channel": "any", "merchant_id": 20, "card_ids": [10]}""",
        // A typo in a field name is an error, not an ignored filter.
        """
        {"amount": "4000", "channel": "in_store", "merchant": 20, "card_ids": [10]}""",
        """
        {"amount": "4000", "channel": "in_store", "merchant_id": "x", "card_ids": [10]}""",
        "not json",
    })
    void unreadableBodyIsAGenericError(String json) {
        assertThat(post(json)).hasStatus(422).bodyJson()
                .isStrictlyEqualTo("""
                        {"detail": [{"type": "invalid_body", "loc": ["body"],
                                     "msg": "the body could not be read: check the field names, types and values"}]}""");
    }
}

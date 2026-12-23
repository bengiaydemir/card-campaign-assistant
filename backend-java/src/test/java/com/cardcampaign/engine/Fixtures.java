package com.cardcampaign.engine;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.List;
import java.util.Set;

/**
 * Test data shaped like the real campaigns, as in the Python engine_factories. Each test
 * changes only the fields it is about, through the builders.
 */
final class Fixtures {

    static final long GROCERIES = 1;
    static final long CLOTHING = 2;
    static final long MARKET = 10;
    static final long SHOE_SHOP = 20;
    static final long GOLD_CARD = 100;
    static final long DEBIT_CARD = 200;

    private Fixtures() {}

    static BigDecimal tl(String amount) {
        return new BigDecimal(amount);
    }

    /** A merchant campaign shaped like the real ones: 300 TL on 2,500 TL at one shop. */
    static CampaignBuilder campaign() {
        return new CampaignBuilder();
    }

    /** A tiered campaign shaped like Mavi's: 300 TL from 3,000 TL, 500 TL from 5,000 TL. */
    static CampaignBuilder tiered() {
        return campaign()
                .reward(new Reward(RewardCalc.FIXED, Payout.POINTS, tl("300")))
                .minSpend(tl("3000"))
                .maxReward(tl("500"))
                .tiers(Tier.ofReward(tl("5000"), tl("500")));
    }

    /**
     * An installments-only campaign shaped like Amazon's: 2 installments from 1,500 TL, 3 from
     * 3,000 TL, 6 from 6,000 TL, all at the cash price.
     */
    static CampaignBuilder installmentsOnly() {
        return campaign()
                .reward(null)
                .maxReward(null)
                .installments(2)
                .minSpend(tl("1500"))
                .tiers(Tier.ofInstallments(tl("3000"), 3), Tier.ofInstallments(tl("6000"), 6));
    }

    static PurchaseBuilder purchase() {
        return new PurchaseBuilder();
    }

    static final class CampaignBuilder {
        private long id = 1;
        private String bank = "Test Bank";
        private String title = "300 TL at Shoe Shop";
        private Long merchantId = SHOE_SHOP;
        private Long categoryId = null;
        private Reward reward = new Reward(RewardCalc.FIXED, Payout.POINTS, tl("300"));
        private MinSpend minSpend = new MinSpend(tl("2500"), true);
        private BigDecimal maxReward = tl("300");
        private Channel channel = Channel.ANY;
        private LocalDate startsAt = LocalDate.of(2026, 12, 1);
        private LocalDate endsAt = LocalDate.of(2026, 12, 31);
        private boolean requiresEnrollment = true;
        private String sourceUrl = "https://example.com/campaigns/test";
        private Set<Long> cardIds = Set.of(GOLD_CARD);
        private List<Tier> tiers = List.of();
        private Integer installments = null;

        CampaignBuilder id(long value) { id = value; return this; }
        CampaignBuilder bank(String value) { bank = value; return this; }
        CampaignBuilder title(String value) { title = value; return this; }
        CampaignBuilder merchantId(Long value) { merchantId = value; return this; }
        CampaignBuilder categoryId(Long value) { categoryId = value; return this; }
        CampaignBuilder reward(Reward value) { reward = value; return this; }
        CampaignBuilder maxReward(BigDecimal value) { maxReward = value; return this; }
        CampaignBuilder channel(Channel value) { channel = value; return this; }
        CampaignBuilder startsAt(LocalDate value) { startsAt = value; return this; }
        CampaignBuilder endsAt(LocalDate value) { endsAt = value; return this; }
        CampaignBuilder cardIds(Long... values) { cardIds = Set.of(values); return this; }
        CampaignBuilder tiers(Tier... values) { tiers = List.of(values); return this; }
        CampaignBuilder installments(Integer value) { installments = value; return this; }

        /** A per-transaction minimum; null for none. */
        CampaignBuilder minSpend(BigDecimal amount) {
            minSpend = amount == null ? null : new MinSpend(amount, true);
            return this;
        }

        /** A minimum added up over the campaign ("toplamda"). */
        CampaignBuilder cumulativeMinSpend(BigDecimal amount) {
            minSpend = new MinSpend(amount, false);
            return this;
        }

        CampaignRule build() {
            return new CampaignRule(id, bank, title, merchantId, categoryId, reward, minSpend,
                    maxReward, channel, startsAt, endsAt, requiresEnrollment, sourceUrl, cardIds,
                    tiers, installments);
        }
    }

    static final class PurchaseBuilder {
        private BigDecimal amount = tl("3000");
        private LocalDate on = LocalDate.of(2026, 12, 15);
        private Channel channel = Channel.IN_STORE;
        private long categoryId = CLOTHING;
        private Long merchantId = SHOE_SHOP;

        PurchaseBuilder amount(String value) { amount = tl(value); return this; }
        PurchaseBuilder on(LocalDate value) { on = value; return this; }
        PurchaseBuilder channel(Channel value) { channel = value; return this; }
        PurchaseBuilder categoryId(long value) { categoryId = value; return this; }
        PurchaseBuilder merchantId(Long value) { merchantId = value; return this; }

        Purchase build() {
            return new Purchase(amount, on, channel, categoryId, merchantId);
        }
    }
}

package com.cardcampaign.recommendation;

import com.cardcampaign.catalog.Bank;
import com.cardcampaign.engine.Channel;
import com.cardcampaign.engine.Payout;
import com.cardcampaign.engine.RewardCalc;
import jakarta.persistence.CollectionTable;
import jakarta.persistence.Column;
import jakarta.persistence.Convert;
import jakarta.persistence.ElementCollection;
import jakarta.persistence.Entity;
import jakarta.persistence.FetchType;
import jakarta.persistence.Id;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.ManyToOne;
import jakarta.persistence.OrderBy;
import jakarta.persistence.Table;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.List;
import java.util.Set;
import org.hibernate.annotations.Immutable;

/**
 * A row of campaigns, with its cards (campaign_cards) and higher steps (campaign_tiers). The
 * columns, their meaning and their constraints are the Python app's: see
 * backend/app/models/campaign.py.
 */
@Entity
@Immutable
@Table(name = "campaigns")
public class Campaign {

    @Id
    private Integer id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "bank_id")
    private Bank bank;

    private String title;

    @Column(name = "merchant_id")
    private Integer merchantId;

    @Column(name = "category_id")
    private Integer categoryId;

    @Convert(converter = EngineEnumConverters.RewardCalcConverter.class)
    @Column(name = "reward_calc")
    private RewardCalc rewardCalc;

    @Convert(converter = EngineEnumConverters.PayoutConverter.class)
    private Payout payout;

    @Column(name = "reward_value")
    private BigDecimal rewardValue;

    @Column(name = "min_spend")
    private BigDecimal minSpend;

    @Column(name = "min_spend_per_transaction")
    private Boolean minSpendPerTransaction;

    @Column(name = "max_reward")
    private BigDecimal maxReward;

    private Integer installments;

    @Convert(converter = EngineEnumConverters.ChannelConverter.class)
    private Channel channel;

    @Column(name = "starts_at")
    private LocalDate startsAt;

    @Column(name = "ends_at")
    private LocalDate endsAt;

    @Column(name = "source_url")
    private String sourceUrl;

    @Column(name = "requires_enrollment")
    private boolean requiresEnrollment;

    @ElementCollection
    @CollectionTable(name = "campaign_cards", joinColumns = @JoinColumn(name = "campaign_id"))
    @Column(name = "card_id")
    private Set<Integer> cardIds;

    // Lowest first, as the engine expects.
    @ElementCollection
    @CollectionTable(name = "campaign_tiers", joinColumns = @JoinColumn(name = "campaign_id"))
    @OrderBy("minSpend")
    private List<TierRow> tiers;

    /** For JPA only. */
    protected Campaign() {}

    public Integer getId() { return id; }
    public Bank getBank() { return bank; }
    public String getTitle() { return title; }
    public Integer getMerchantId() { return merchantId; }
    public Integer getCategoryId() { return categoryId; }
    public RewardCalc getRewardCalc() { return rewardCalc; }
    public Payout getPayout() { return payout; }
    public BigDecimal getRewardValue() { return rewardValue; }
    public BigDecimal getMinSpend() { return minSpend; }
    public Boolean getMinSpendPerTransaction() { return minSpendPerTransaction; }
    public BigDecimal getMaxReward() { return maxReward; }
    public Integer getInstallments() { return installments; }
    public Channel getChannel() { return channel; }
    public LocalDate getStartsAt() { return startsAt; }
    public LocalDate getEndsAt() { return endsAt; }
    public String getSourceUrl() { return sourceUrl; }
    public boolean isRequiresEnrollment() { return requiresEnrollment; }
    public Set<Integer> getCardIds() { return cardIds; }
    public List<TierRow> getTiers() { return tiers; }
}

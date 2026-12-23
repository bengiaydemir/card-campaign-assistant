package com.cardcampaign.engine;

import java.math.BigDecimal;
import java.util.Objects;

/** A campaign that applies to the purchase when paid with this card. */
public record Offer(CampaignRule campaign, long cardId, BigDecimal reward, Integer installments)
        implements Ranked {

    public Offer {
        Objects.requireNonNull(campaign, "campaign");
    }
}

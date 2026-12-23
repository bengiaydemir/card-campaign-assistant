package com.cardcampaign.engine;

import java.math.BigDecimal;

/**
 * What the ranking compares: an {@link Offer} or a {@link NearMiss}. Sealed, so these two are
 * the only kinds and a switch over them needs no default.
 */
public sealed interface Ranked permits Offer, NearMiss {

    CampaignRule campaign();

    long cardId();

    /** TL; null when the campaign only gives installments. */
    BigDecimal reward();

    /** At the cash price; null when the campaign gives none. */
    Integer installments();
}

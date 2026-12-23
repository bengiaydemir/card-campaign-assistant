package com.cardcampaign.engine;

/** Why a campaign does not apply, checked in this order. */
public enum Reason {
    OTHER_TARGET,
    NOT_STARTED,
    ENDED,
    OTHER_CHANNEL,
    CARD_NOT_INCLUDED,
    BELOW_MIN_SPEND
}

package com.cardcampaign.engine;

/** Where a purchase happens, or where a campaign is valid. */
public enum Channel {
    ONLINE,
    IN_STORE,
    /** Campaigns only: a purchase happens either online or in a store. */
    ANY
}

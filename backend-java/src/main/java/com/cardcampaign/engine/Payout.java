package com.cardcampaign.engine;

/** How a reward is paid. */
public enum Payout {
    /**
     * Bonus, MaxiPuan, chip-para. Campaign pages state the reward in TL ("300 TL MaxiPuan"),
     * so the value is that TL amount; but points are not cash: they cannot be withdrawn, are
     * spent only at member merchants and expire.
     */
    POINTS,
    /** Credited to the card balance or the statement. */
    CASHBACK,
    /** Taken off the price at checkout. */
    DISCOUNT
}

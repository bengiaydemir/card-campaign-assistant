package com.cardcampaign.engine;

/**
 * How a reward is computed. Independent of how it is paid: banks offer "%10 bonus" (percent,
 * points), "%10 nakit iade" (percent, cashback), "400 TL chip-para" (fixed, points) and
 * "600 TL indirim" (fixed, discount).
 */
public enum RewardCalc {
    /** A percentage of the purchase amount. */
    PERCENT,
    /** A fixed TL amount. */
    FIXED
}

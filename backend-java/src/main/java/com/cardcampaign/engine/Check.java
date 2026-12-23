package com.cardcampaign.engine;

import java.math.BigDecimal;
import java.util.Objects;

/**
 * Whether a campaign applies to a purchase made with a given card. When it does not, the
 * reason is kept: the user needs it ("this card is excluded", "only online"), and "spend 500
 * TL more" is a useful suggestion, not just a failure.
 *
 * @param reason null when the campaign applies
 * @param shortfall with {@link Reason#BELOW_MIN_SPEND} only: how much more reaches the minimum
 */
public record Check(Reason reason, BigDecimal shortfall) {

    public static final Check APPLIES = new Check(null, null);

    public Check {
        if ((reason == Reason.BELOW_MIN_SPEND) != (shortfall != null)) {
            throw new IllegalArgumentException("a shortfall comes with BELOW_MIN_SPEND only");
        }
    }

    public static Check fails(Reason reason) {
        return new Check(Objects.requireNonNull(reason, "reason"), null);
    }

    public static Check belowMinSpend(BigDecimal shortfall) {
        return new Check(Reason.BELOW_MIN_SPEND, Objects.requireNonNull(shortfall, "shortfall"));
    }

    public boolean applies() {
        return reason == null;
    }
}

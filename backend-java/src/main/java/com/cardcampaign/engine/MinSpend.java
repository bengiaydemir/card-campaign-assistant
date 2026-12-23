package com.cardcampaign.engine;

import java.math.BigDecimal;
import java.util.Objects;

/**
 * A campaign's minimum spend: in one transaction ("tek seferde") or added up over the
 * campaign ("toplamda"). The engine checks both against the purchase alone: it does not know
 * earlier purchases, so it cannot promise more.
 */
public record MinSpend(BigDecimal amount, boolean perTransaction) {

    public MinSpend {
        Objects.requireNonNull(amount, "amount");
        if (amount.signum() <= 0) {
            throw new IllegalArgumentException("a minimum spend must be positive");
        }
    }
}

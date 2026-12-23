package com.cardcampaign.recommendation;

/** The request names a merchant that is not in the database. */
public class UnknownMerchantException extends RuntimeException {

    private static final long serialVersionUID = 1L;

    public UnknownMerchantException() {
        // No id in the message: it would reach the logs as client input.
        super("unknown merchant");
    }
}

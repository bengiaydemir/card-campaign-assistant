package com.cardcampaign.recommendation;

import jakarta.validation.constraints.Digits;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Positive;
import jakarta.validation.constraints.Size;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.List;

/**
 * What is being bought, and with which cards. The limits are the Python API's, checked before
 * the request reaches the database or the engine, so a malformed or oversized body costs one
 * validation error, not a query. Messages are fixed English: no locale changes them, and none
 * echoes the rejected value.
 *
 * @param on omitted: today in Türkiye
 * @param cardIds the cards to compare. The Python API uses the signed-in user's wallet; this
 *     service has no users, so the client sends them, at most a wallet's worth.
 */
@ExactlyOneTarget
public record RecommendationRequest(
        @NotNull(message = "required")
        @Positive(message = "must be greater than 0")
        @Digits(integer = 8, fraction = 2, message = "at most 8 digits and 2 decimal places")
        BigDecimal amount,

        LocalDate on,

        @NotNull(message = "required")
        PurchaseChannel channel,

        @Positive(message = "must be greater than 0")
        @Max(value = Integer.MAX_VALUE, message = "must be a database id")
        Integer merchantId,

        @Positive(message = "must be greater than 0")
        @Max(value = Integer.MAX_VALUE, message = "must be a database id")
        Integer categoryId,

        @NotNull(message = "required")
        @Size(max = 20, message = "at most 20 cards")
        List<@NotNull(message = "required") @Positive(message = "must be greater than 0") Integer>
                cardIds) {}

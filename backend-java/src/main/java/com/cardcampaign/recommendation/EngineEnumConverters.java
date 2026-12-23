package com.cardcampaign.recommendation;

import com.cardcampaign.engine.Channel;
import com.cardcampaign.engine.Payout;
import com.cardcampaign.engine.RewardCalc;
import jakarta.persistence.AttributeConverter;
import jakarta.persistence.Converter;
import java.util.Locale;

/**
 * The engine's enums as the Python app stores them: lower case values in VARCHAR columns
 * ("percent", "in_store"). The engine knows nothing about the database, so the mapping lives
 * here.
 */
final class EngineEnumConverters {

    private EngineEnumConverters() {}

    /**
     * Locale.ROOT on purpose: under a Turkish default locale "in_store".toUpperCase() is
     * "İN_STORE", with a dotted capital I, and no enum constant matches it.
     */
    abstract static class LowerCase<E extends Enum<E>> implements AttributeConverter<E, String> {

        private final Class<E> type;

        LowerCase(Class<E> type) {
            this.type = type;
        }

        @Override
        public String convertToDatabaseColumn(E value) {
            return value == null ? null : value.name().toLowerCase(Locale.ROOT);
        }

        @Override
        public E convertToEntityAttribute(String value) {
            return value == null ? null : Enum.valueOf(type, value.toUpperCase(Locale.ROOT));
        }
    }

    @Converter
    static final class RewardCalcConverter extends LowerCase<RewardCalc> {
        RewardCalcConverter() {
            super(RewardCalc.class);
        }
    }

    @Converter
    static final class PayoutConverter extends LowerCase<Payout> {
        PayoutConverter() {
            super(Payout.class);
        }
    }

    @Converter
    static final class ChannelConverter extends LowerCase<Channel> {
        ChannelConverter() {
            super(Channel.class);
        }
    }
}

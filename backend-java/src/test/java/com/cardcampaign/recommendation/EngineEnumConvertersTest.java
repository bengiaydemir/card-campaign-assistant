package com.cardcampaign.recommendation;

import static org.assertj.core.api.Assertions.assertThat;

import com.cardcampaign.engine.Channel;
import com.cardcampaign.engine.Payout;
import java.util.Locale;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

class EngineEnumConvertersTest {

    private Locale saved;

    @BeforeEach
    void turkishLocale() {
        // The trap: under tr-TR, "in_store".toUpperCase() is "İN_STORE".
        saved = Locale.getDefault();
        Locale.setDefault(Locale.forLanguageTag("tr-TR"));
    }

    @AfterEach
    void restoreLocale() {
        Locale.setDefault(saved);
    }

    @Test
    void readsStoredValuesUnderATurkishLocale() {
        var channel = new EngineEnumConverters.ChannelConverter();

        assertThat(channel.convertToEntityAttribute("in_store")).isEqualTo(Channel.IN_STORE);
        assertThat(channel.convertToEntityAttribute("online")).isEqualTo(Channel.ONLINE);
    }

    @Test
    void writesLowerCaseValuesUnderATurkishLocale() {
        // Under tr-TR, "IN_STORE".toLowerCase() would be "ın_store", with a dotless i.
        assertThat(new EngineEnumConverters.ChannelConverter().convertToDatabaseColumn(Channel.IN_STORE))
                .isEqualTo("in_store");
        assertThat(new EngineEnumConverters.PayoutConverter().convertToDatabaseColumn(Payout.POINTS))
                .isEqualTo("points");
    }

    @Test
    void nullStaysNull() {
        assertThat(new EngineEnumConverters.PayoutConverter().convertToEntityAttribute(null)).isNull();
    }
}

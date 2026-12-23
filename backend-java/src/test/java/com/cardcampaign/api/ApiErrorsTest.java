package com.cardcampaign.api;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;

class ApiErrorsTest {

    @Test
    void fieldPathsBecomePydanticLocations() {
        assertThat(ApiErrors.path("cardIds[2]")).containsExactly("card_ids", 2);
        assertThat(ApiErrors.path("merchantId")).containsExactly("merchant_id");
    }

    @Test
    void constraintCodesBecomeSnakeCase() {
        assertThat(ApiErrors.snakeCase("NotNull")).isEqualTo("not_null");
        assertThat(ApiErrors.snakeCase("ExactlyOneTarget")).isEqualTo("exactly_one_target");
        assertThat(ApiErrors.snakeCase(null)).isEqualTo("invalid");
    }
}

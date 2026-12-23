package com.cardcampaign.engine;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;

/** Proves the build works: JUnit runs and the code is compiled for Java 25. */
class BuildSmokeTest {

    @Test
    void runsOnJava25OrLater() {
        assertThat(Runtime.version().feature()).isGreaterThanOrEqualTo(25);
    }
}

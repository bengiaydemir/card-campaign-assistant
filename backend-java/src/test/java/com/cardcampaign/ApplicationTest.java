package com.cardcampaign;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.sql.Connection;
import java.sql.SQLException;
import javax.sql.DataSource;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.context.annotation.Import;
import org.springframework.dao.DataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.web.servlet.assertj.MockMvcTester;

@SpringBootTest(properties = "DB_READER_PASSWORD=unused-the-container-sets-it")
@AutoConfigureMockMvc
@Import(PostgresContainer.class)
class ApplicationTest {

    @Autowired
    MockMvcTester mvc;

    @Autowired
    DataSource dataSource;

    @Test
    void healthIsUpWithoutDetails() {
        var body = assertThat(mvc.get().uri("/actuator/health")).hasStatusOk().bodyJson();

        body.extractingPath("$.status").isEqualTo("UP");
        // No components: the database's state, version or disk space stay private. The
        // liveness and readiness group names are listed, which tell nothing.
        body.doesNotHavePath("$.components");
        body.doesNotHavePath("$.details");
    }

    @Test
    void readinessProbeChecksTheApplication() {
        assertThat(mvc.get().uri("/actuator/health/readiness"))
                .hasStatusOk()
                .bodyJson()
                .extractingPath("$.status")
                .isEqualTo("UP");
    }

    @Test
    void securityHeadersOnEveryResponseAndNoServerName() {
        for (String uri : new String[] {"/actuator/health", "/no-such-page"}) {
            var result = mvc.get().uri(uri).exchange();
            assertThat(result).headers()
                    .hasValue("X-Content-Type-Options", "nosniff")
                    .hasValue("X-Frame-Options", "DENY")
                    .hasValue("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
                    .hasValue("Referrer-Policy", "no-referrer")
                    .hasValue("Cache-Control", "no-store")
                    .doesNotContainHeader("Server");
        }
    }

    @Test
    void onlyHealthIsExposed() {
        assertThat(mvc.get().uri("/actuator/env")).hasStatus(404);
        assertThat(mvc.get().uri("/actuator/beans")).hasStatus(404);
    }

    @Test
    void connectionsAreReadOnly() throws SQLException {
        try (Connection connection = dataSource.getConnection()) {
            assertThat(connection.isReadOnly()).isTrue();
        }
    }

    @Test
    void serverRejectsWritesEvenInAutocommit() {
        // In the tests the app connects as the container's superuser, so the grants do not
        // stop this write: only the driver's readOnlyMode=always does.
        JdbcTemplate jdbc = new JdbcTemplate(dataSource);

        assertThatThrownBy(() -> jdbc.update("INSERT INTO categories (name) VALUES ('nope')"))
                .isInstanceOf(DataAccessException.class)
                .hasMessageContaining("read-only transaction");
    }
}

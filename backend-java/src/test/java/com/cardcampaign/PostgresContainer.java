package com.cardcampaign;

import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.context.annotation.Bean;
import org.testcontainers.postgresql.PostgreSQLContainer;
import org.testcontainers.utility.DockerImageName;

/**
 * A real PostgreSQL for the integration tests, the same image and digest as compose.yaml.
 * {@code @ServiceConnection} points the datasource at it, in place of application.yaml.
 *
 * <p>On start it runs schema.sql, the Alembic migrations as SQL (CI checks it is current),
 * then test-data.sql.
 */
@TestConfiguration(proxyBeanMethods = false)
public class PostgresContainer {

    static final DockerImageName IMAGE = DockerImageName
            .parse("postgres:18-alpine@sha256:0115267ab5a509022df9319c77be365cef335adb71556c75f60f5360ee247e71")
            .asCompatibleSubstituteFor("postgres");

    @Bean
    @ServiceConnection
    PostgreSQLContainer postgres() {
        return new PostgreSQLContainer(IMAGE).withInitScripts("schema.sql", "test-data.sql");
    }
}

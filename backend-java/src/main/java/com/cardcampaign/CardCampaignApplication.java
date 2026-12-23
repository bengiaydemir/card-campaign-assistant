package com.cardcampaign;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

/**
 * A read-only API over the Python app's database: the catalog and recommendations, computed
 * by the Java engine in {@code com.cardcampaign.engine}. It connects as the reader role, which
 * can only SELECT; the schema belongs to the Python app's Alembic migrations.
 */
@SpringBootApplication
public class CardCampaignApplication {

    public static void main(String[] args) {
        SpringApplication.run(CardCampaignApplication.class, args);
    }
}

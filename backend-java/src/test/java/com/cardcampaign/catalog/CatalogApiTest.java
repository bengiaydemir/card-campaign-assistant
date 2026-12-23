package com.cardcampaign.catalog;

import static org.assertj.core.api.Assertions.assertThat;

import com.cardcampaign.PostgresContainer;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.context.annotation.Import;
import org.springframework.test.web.servlet.assertj.MockMvcTester;

/** The same responses as the Python API's catalog endpoints, against test-data.sql. */
@SpringBootTest(properties = "DB_READER_PASSWORD=unused-the-container-sets-it")
@AutoConfigureMockMvc
@Import(PostgresContainer.class)
class CatalogApiTest {

    @Autowired
    MockMvcTester mvc;

    @Test
    void categoriesSortedByName() {
        assertThat(mvc.get().uri("/api/v1/categories"))
                .hasStatusOk()
                .bodyJson()
                .isStrictlyEqualTo("""
                        [{"id": 2, "name": "Giyim"}, {"id": 1, "name": "Market"}]""");
    }

    @Test
    void merchantsCarryTheirCategoryInSnakeCase() {
        assertThat(mvc.get().uri("/api/v1/merchants"))
                .hasStatusOk()
                .bodyJson()
                .isStrictlyEqualTo("""
                        [{"id": 21, "name": "FLO", "category_id": 2},
                         {"id": 20, "name": "Mavi", "category_id": 2}]""");
    }

    @Test
    void cardsSortedByBankThenName() {
        assertThat(mvc.get().uri("/api/v1/cards"))
                .hasStatusOk()
                .bodyJson()
                .isStrictlyEqualTo("""
                        [{"id": 12, "name": "Axess", "bank": "Akbank"},
                         {"id": 11, "name": "Wings", "bank": "Akbank"},
                         {"id": 10, "name": "World", "bank": "Yapı Kredi"}]""");
    }

    @Test
    void catalogIsReadOnly() {
        assertThat(mvc.post().uri("/api/v1/categories")).hasStatus(405);
    }
}

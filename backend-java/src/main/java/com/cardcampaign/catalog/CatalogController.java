package com.cardcampaign.catalog;

import com.cardcampaign.catalog.CatalogItems.CardItem;
import com.cardcampaign.catalog.CatalogItems.CategoryItem;
import com.cardcampaign.catalog.CatalogItems.MerchantItem;
import java.util.List;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * Read-only lists of the ids a recommendation request refers to. Plain reads with no rules of
 * their own, so the controller calls the repository directly, as the Python routes do: a
 * service layer here would only pass the call through.
 */
@RestController
@RequestMapping("/api/v1")
public class CatalogController {

    private final CatalogRepository catalog;

    public CatalogController(CatalogRepository catalog) {
        this.catalog = catalog;
    }

    @GetMapping("/categories")
    public List<CategoryItem> categories() {
        return catalog.categories();
    }

    @GetMapping("/merchants")
    public List<MerchantItem> merchants() {
        return catalog.merchants();
    }

    @GetMapping("/cards")
    public List<CardItem> cards() {
        return catalog.cards();
    }
}

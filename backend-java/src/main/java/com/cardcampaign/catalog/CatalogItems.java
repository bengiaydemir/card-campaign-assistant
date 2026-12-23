package com.cardcampaign.catalog;

/**
 * What the catalog endpoints return: the same fields as the Python API's schemas/catalog.py.
 * Only these fields leave the API: a column added to an entity later stays private.
 */
public final class CatalogItems {

    private CatalogItems() {}

    public record CategoryItem(int id, String name) {}

    public record MerchantItem(int id, String name, int categoryId) {}

    public record CardItem(int id, String name, String bank) {}
}

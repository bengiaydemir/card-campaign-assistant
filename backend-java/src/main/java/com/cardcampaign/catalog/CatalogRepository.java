package com.cardcampaign.catalog;

import com.cardcampaign.catalog.CatalogItems.CardItem;
import com.cardcampaign.catalog.CatalogItems.CategoryItem;
import com.cardcampaign.catalog.CatalogItems.MerchantItem;
import java.util.List;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.Repository;

/**
 * The catalog lists, sorted as the Python API sorts them. Each query selects straight into the
 * response record (a constructor expression), so no entity is loaded or managed at all.
 *
 * <p>{@code Repository}, not {@code JpaRepository}: only the methods declared here exist.
 */
public interface CatalogRepository extends Repository<Category, Integer> {

    @Query("select new com.cardcampaign.catalog.CatalogItems$CategoryItem(c.id, c.name)"
            + " from Category c order by c.name")
    List<CategoryItem> categories();

    @Query("select new com.cardcampaign.catalog.CatalogItems$MerchantItem(m.id, m.name, m.categoryId)"
            + " from Merchant m order by m.name")
    List<MerchantItem> merchants();

    @Query("select new com.cardcampaign.catalog.CatalogItems$CardItem(c.id, c.name, b.name)"
            + " from Card c join c.bank b order by b.name, c.name")
    List<CardItem> cards();
}

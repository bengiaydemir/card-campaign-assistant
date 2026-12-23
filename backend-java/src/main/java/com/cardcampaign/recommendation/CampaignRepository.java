package com.cardcampaign.recommendation;

import java.time.LocalDate;
import java.util.List;
import java.util.Optional;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.Repository;
import org.springframework.data.repository.query.Param;

/**
 * Campaigns running on a date that target a merchant or a category: only a coarse filter, as
 * in backend/app/repositories/campaigns.py. The engine still checks every rule itself; channel,
 * cards and minimum spend stay out of the query, because a campaign that fails only the
 * minimum is still worth suggesting.
 */
public interface CampaignRepository extends Repository<Campaign, Integer> {

    /** A merchant's campaigns, and those of its category, which cover every merchant in it. */
    @Query("select c from Campaign c join fetch c.bank"
            + " where (c.merchantId = :merchantId or c.categoryId = :categoryId)"
            + " and c.startsAt <= :on and c.endsAt >= :on order by c.id")
    List<Campaign> forMerchant(
            @Param("merchantId") int merchantId,
            @Param("categoryId") int categoryId,
            @Param("on") LocalDate on);

    /**
     * Without a known merchant only the category can match. A separate query rather than a
     * null merchant id: comparing merchant_id to NULL would never match, and a nullable
     * parameter would make the query harder to read than two plain ones.
     */
    @Query("select c from Campaign c join fetch c.bank"
            + " where c.categoryId = :categoryId"
            + " and c.startsAt <= :on and c.endsAt >= :on order by c.id")
    List<Campaign> forCategory(@Param("categoryId") int categoryId, @Param("on") LocalDate on);

    /** The merchant's category: always from the database, never from the client. */
    @Query("select m.categoryId from com.cardcampaign.catalog.Merchant m where m.id = :id")
    Optional<Integer> categoryOfMerchant(@Param("id") int merchantId);
}

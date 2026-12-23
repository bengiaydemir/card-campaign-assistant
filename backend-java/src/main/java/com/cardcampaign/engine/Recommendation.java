package com.cardcampaign.engine;

import java.util.List;

/** The offers a purchase earns, best first, and the near misses, best first. */
public record Recommendation(List<Offer> offers, List<NearMiss> nearMisses) {

    public Recommendation {
        offers = List.copyOf(offers);
        nearMisses = List.copyOf(nearMisses);
    }
}

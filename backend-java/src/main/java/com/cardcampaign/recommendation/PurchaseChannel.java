package com.cardcampaign.recommendation;

import com.cardcampaign.engine.Channel;
import com.fasterxml.jackson.annotation.JsonProperty;

/**
 * Where a purchase happens, as a client sends it. Not the engine's Channel: "any" describes
 * campaigns only, so a request cannot say it.
 */
public enum PurchaseChannel {
    @JsonProperty("online")
    ONLINE(Channel.ONLINE),
    @JsonProperty("in_store")
    IN_STORE(Channel.IN_STORE);

    private final Channel engine;

    PurchaseChannel(Channel engine) {
        this.engine = engine;
    }

    Channel engine() {
        return engine;
    }
}

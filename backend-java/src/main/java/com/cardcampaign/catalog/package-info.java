/**
 * The catalog: banks, cards, categories and merchants, read from the Python app's tables.
 *
 * <p>Entities are {@code @Immutable} and the repositories extend the bare {@code Repository}
 * interface, so no save or delete method exists to call: this service only reads.
 */
package com.cardcampaign.catalog;

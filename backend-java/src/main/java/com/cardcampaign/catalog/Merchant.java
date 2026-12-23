package com.cardcampaign.catalog;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import org.hibernate.annotations.Immutable;

@Entity
@Immutable
@Table(name = "merchants")
public class Merchant {

    @Id
    private Integer id;

    private String name;

    // The id, not a @ManyToOne: the catalog and the engine need only the id, and a plain
    // column cannot trigger a lazy load.
    @Column(name = "category_id")
    private Integer categoryId;

    /** For JPA only. */
    protected Merchant() {}

    public Integer getId() {
        return id;
    }

    public String getName() {
        return name;
    }

    public Integer getCategoryId() {
        return categoryId;
    }
}

package com.cardcampaign.catalog;

import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import org.hibernate.annotations.Immutable;

@Entity
@Immutable
@Table(name = "categories")
public class Category {

    @Id
    private Integer id;

    private String name;

    /** For JPA only. */
    protected Category() {}

    public Integer getId() {
        return id;
    }

    public String getName() {
        return name;
    }
}

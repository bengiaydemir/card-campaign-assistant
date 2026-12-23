package com.cardcampaign.catalog;

import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import org.hibernate.annotations.Immutable;

@Entity
@Immutable
@Table(name = "banks")
public class Bank {

    @Id
    private Integer id;

    private String name;

    /** For JPA only. */
    protected Bank() {}

    public Integer getId() {
        return id;
    }

    public String getName() {
        return name;
    }
}

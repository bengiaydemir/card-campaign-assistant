BEGIN;

CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL, 
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> 490ab1c97a47

CREATE TABLE banks (
    id SERIAL NOT NULL, 
    name VARCHAR(100) NOT NULL, 
    CONSTRAINT pk_banks PRIMARY KEY (id), 
    CONSTRAINT ck_banks_name_not_empty CHECK (length(btrim(name)) > 0), 
    CONSTRAINT uq_banks_name UNIQUE (name)
);

CREATE TABLE cards (
    id SERIAL NOT NULL, 
    bank_id INTEGER NOT NULL, 
    name VARCHAR(100) NOT NULL, 
    CONSTRAINT pk_cards PRIMARY KEY (id), 
    CONSTRAINT ck_cards_name_not_empty CHECK (length(btrim(name)) > 0), 
    CONSTRAINT fk_cards_bank_id_banks FOREIGN KEY(bank_id) REFERENCES banks (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_cards_bank_id_name UNIQUE (bank_id, name)
);

INSERT INTO alembic_version (version_num) VALUES ('490ab1c97a47') RETURNING alembic_version.version_num;

-- Running upgrade 490ab1c97a47 -> 2a79f0edcef7

CREATE TABLE categories (
    id SERIAL NOT NULL, 
    name VARCHAR(100) NOT NULL, 
    CONSTRAINT pk_categories PRIMARY KEY (id), 
    CONSTRAINT ck_categories_name_not_empty CHECK (length(btrim(name)) > 0), 
    CONSTRAINT uq_categories_name UNIQUE (name)
);

CREATE TABLE merchants (
    id SERIAL NOT NULL, 
    name VARCHAR(100) NOT NULL, 
    category_id INTEGER NOT NULL, 
    CONSTRAINT pk_merchants PRIMARY KEY (id), 
    CONSTRAINT ck_merchants_name_not_empty CHECK (length(btrim(name)) > 0), 
    CONSTRAINT fk_merchants_category_id_categories FOREIGN KEY(category_id) REFERENCES categories (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_merchants_name UNIQUE (name)
);

CREATE INDEX ix_merchants_category_id ON merchants (category_id);

UPDATE alembic_version SET version_num='2a79f0edcef7' WHERE alembic_version.version_num = '490ab1c97a47';

-- Running upgrade 2a79f0edcef7 -> fc62d8f24806

CREATE TABLE campaigns (
    id SERIAL NOT NULL, 
    bank_id INTEGER NOT NULL, 
    title VARCHAR(200) NOT NULL, 
    merchant_id INTEGER, 
    category_id INTEGER, 
    reward_type VARCHAR(20) NOT NULL, 
    reward_value NUMERIC(12, 2) NOT NULL, 
    min_spend NUMERIC(12, 2), 
    max_reward NUMERIC(12, 2), 
    channel VARCHAR(20) NOT NULL, 
    starts_at DATE NOT NULL, 
    ends_at DATE NOT NULL, 
    CONSTRAINT pk_campaigns PRIMARY KEY (id), 
    CONSTRAINT ck_campaigns_percent_at_most_100 CHECK (reward_type <> 'percent_discount' OR reward_value <= 100), 
    CONSTRAINT ck_campaigns_valid_date_range CHECK (ends_at >= starts_at), 
    CONSTRAINT ck_campaigns_title_not_empty CHECK (length(btrim(title)) > 0), 
    CONSTRAINT ck_campaigns_max_reward_positive CHECK (max_reward IS NULL OR max_reward > 0), 
    CONSTRAINT ck_campaigns_min_spend_positive CHECK (min_spend IS NULL OR min_spend > 0), 
    CONSTRAINT ck_campaigns_one_target CHECK (num_nonnulls(merchant_id, category_id) = 1), 
    CONSTRAINT ck_campaigns_reward_value_positive CHECK (reward_value > 0), 
    CONSTRAINT fk_campaigns_bank_id_banks FOREIGN KEY(bank_id) REFERENCES banks (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_campaigns_category_id_categories FOREIGN KEY(category_id) REFERENCES categories (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_campaigns_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE RESTRICT, 
    CONSTRAINT ck_campaigns_reward_type CHECK (reward_type IN ('percent_discount', 'fixed_cashback', 'points')), 
    CONSTRAINT ck_campaigns_channel CHECK (channel IN ('online', 'in_store', 'any'))
);

CREATE INDEX ix_campaigns_bank_id ON campaigns (bank_id);

CREATE INDEX ix_campaigns_category_id ON campaigns (category_id);

CREATE INDEX ix_campaigns_merchant_id ON campaigns (merchant_id);

UPDATE alembic_version SET version_num='fc62d8f24806' WHERE alembic_version.version_num = '2a79f0edcef7';

-- Running upgrade fc62d8f24806 -> e2a8cefea185

ALTER TABLE campaigns ADD CONSTRAINT uq_campaigns_id_bank_id UNIQUE (id, bank_id);

ALTER TABLE cards ADD CONSTRAINT uq_cards_id_bank_id UNIQUE (id, bank_id);

ALTER TABLE campaigns ADD COLUMN source_url VARCHAR(500) NOT NULL;

ALTER TABLE campaigns ADD COLUMN requires_enrollment BOOLEAN NOT NULL;

ALTER TABLE campaigns ADD CONSTRAINT ck_campaigns_source_url_https CHECK (source_url LIKE 'https://%');

CREATE TABLE campaign_cards (
    campaign_id INTEGER NOT NULL, 
    card_id INTEGER NOT NULL, 
    bank_id INTEGER NOT NULL, 
    CONSTRAINT pk_campaign_cards PRIMARY KEY (campaign_id, card_id), 
    CONSTRAINT fk_campaign_cards_campaign_id_campaigns FOREIGN KEY(campaign_id, bank_id) REFERENCES campaigns (id, bank_id) ON DELETE CASCADE, 
    CONSTRAINT fk_campaign_cards_card_id_cards FOREIGN KEY(card_id, bank_id) REFERENCES cards (id, bank_id) ON DELETE RESTRICT
);

CREATE INDEX ix_campaign_cards_card_id ON campaign_cards (card_id);

UPDATE alembic_version SET version_num='e2a8cefea185' WHERE alembic_version.version_num = 'fc62d8f24806';

-- Running upgrade e2a8cefea185 -> dd6be9cc675d

ALTER TABLE campaigns DROP CONSTRAINT ck_campaigns_percent_at_most_100;

ALTER TABLE campaigns DROP CONSTRAINT ck_campaigns_reward_type;

ALTER TABLE campaigns DROP COLUMN reward_type;

ALTER TABLE campaigns ADD COLUMN reward_calc VARCHAR(20) NOT NULL;

ALTER TABLE campaigns ADD COLUMN payout VARCHAR(20) NOT NULL;

ALTER TABLE campaigns ADD COLUMN min_spend_per_transaction BOOLEAN;

ALTER TABLE campaigns ADD CONSTRAINT ck_campaigns_reward_calc CHECK (reward_calc IN ('percent', 'fixed'));

ALTER TABLE campaigns ADD CONSTRAINT ck_campaigns_payout CHECK (payout IN ('points', 'cashback', 'discount'));

ALTER TABLE campaigns ADD CONSTRAINT ck_campaigns_percent_at_most_100 CHECK (reward_calc <> 'percent' OR reward_value <= 100);

ALTER TABLE campaigns ADD CONSTRAINT ck_campaigns_min_spend_scope_matches CHECK ((min_spend IS NULL) = (min_spend_per_transaction IS NULL));

UPDATE alembic_version SET version_num='dd6be9cc675d' WHERE alembic_version.version_num = 'e2a8cefea185';

-- Running upgrade dd6be9cc675d -> 5c71e827c301

ALTER TABLE campaigns ADD CONSTRAINT uq_campaigns_bank_id_source_url_title UNIQUE (bank_id, source_url, title);

UPDATE alembic_version SET version_num='5c71e827c301' WHERE alembic_version.version_num = 'dd6be9cc675d';

-- Running upgrade 5c71e827c301 -> 29d8541bf4bf

CREATE TABLE campaign_tiers (
    campaign_id INTEGER NOT NULL, 
    min_spend NUMERIC(12, 2) NOT NULL, 
    reward_value NUMERIC(12, 2) NOT NULL, 
    CONSTRAINT pk_campaign_tiers PRIMARY KEY (campaign_id, min_spend), 
    CONSTRAINT ck_campaign_tiers_min_spend_positive CHECK (min_spend > 0), 
    CONSTRAINT ck_campaign_tiers_reward_value_positive CHECK (reward_value > 0), 
    CONSTRAINT fk_campaign_tiers_campaign_id_campaigns FOREIGN KEY(campaign_id) REFERENCES campaigns (id) ON DELETE CASCADE
);

UPDATE alembic_version SET version_num='29d8541bf4bf' WHERE alembic_version.version_num = '5c71e827c301';

-- Running upgrade 29d8541bf4bf -> 36473196377b

ALTER TABLE campaigns ADD COLUMN installments INTEGER;

ALTER TABLE campaigns ALTER COLUMN reward_calc DROP NOT NULL;

ALTER TABLE campaigns ALTER COLUMN payout DROP NOT NULL;

ALTER TABLE campaigns ALTER COLUMN reward_value DROP NOT NULL;

ALTER TABLE campaigns ADD CONSTRAINT ck_campaigns_gives_something CHECK (reward_value IS NOT NULL OR installments IS NOT NULL);

ALTER TABLE campaigns ADD CONSTRAINT ck_campaigns_reward_complete CHECK (num_nonnulls(reward_calc, payout, reward_value) IN (0, 3));

ALTER TABLE campaigns ADD CONSTRAINT ck_campaigns_max_reward_needs_reward CHECK (max_reward IS NULL OR reward_value IS NOT NULL);

ALTER TABLE campaigns ADD CONSTRAINT ck_campaigns_installments_in_range CHECK (installments BETWEEN 2 AND 36);

UPDATE alembic_version SET version_num='36473196377b' WHERE alembic_version.version_num = '29d8541bf4bf';

-- Running upgrade 36473196377b -> 8b1d4e2f6a90

ALTER TABLE campaign_tiers ADD COLUMN installments INTEGER;

ALTER TABLE campaign_tiers ALTER COLUMN reward_value DROP NOT NULL;

ALTER TABLE campaign_tiers ADD CONSTRAINT ck_campaign_tiers_gives_something CHECK (reward_value IS NOT NULL OR installments IS NOT NULL);

ALTER TABLE campaign_tiers ADD CONSTRAINT ck_campaign_tiers_installments_in_range CHECK (installments BETWEEN 2 AND 36);

UPDATE alembic_version SET version_num='8b1d4e2f6a90' WHERE alembic_version.version_num = '36473196377b';

-- Running upgrade 8b1d4e2f6a90 -> e9a3ea4db51a

CREATE TABLE users (
    id SERIAL NOT NULL, 
    username VARCHAR(32) NOT NULL, 
    password_hash VARCHAR(255) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_users PRIMARY KEY (id), 
    CONSTRAINT ck_users_password_hash_argon2id CHECK (password_hash LIKE '$argon2id$%'), 
    CONSTRAINT ck_users_username_format CHECK (username ~ '^[a-z0-9_]{3,32}$'), 
    CONSTRAINT uq_users_username UNIQUE (username)
);

UPDATE alembic_version SET version_num='e9a3ea4db51a' WHERE alembic_version.version_num = '8b1d4e2f6a90';

-- Running upgrade e9a3ea4db51a -> b7c41e9d2f53

CREATE TABLE user_cards (
    user_id INTEGER NOT NULL, 
    card_id INTEGER NOT NULL, 
    CONSTRAINT pk_user_cards PRIMARY KEY (user_id, card_id), 
    CONSTRAINT fk_user_cards_card_id_cards FOREIGN KEY(card_id) REFERENCES cards (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_user_cards_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_user_cards_card_id ON user_cards (card_id);

UPDATE alembic_version SET version_num='b7c41e9d2f53' WHERE alembic_version.version_num = 'e9a3ea4db51a';

COMMIT;


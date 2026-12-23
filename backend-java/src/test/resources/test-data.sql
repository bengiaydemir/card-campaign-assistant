-- Catalog rows for the integration tests, loaded after schema.sql. Ids are explicit so the
-- tests can name them; the app can only read, so every test shares these rows safely.
INSERT INTO banks (id, name) VALUES (1, 'Yapı Kredi'), (2, 'Akbank');
INSERT INTO cards (id, bank_id, name) VALUES (10, 1, 'World'), (11, 2, 'Wings'), (12, 2, 'Axess');
INSERT INTO categories (id, name) VALUES (1, 'Market'), (2, 'Giyim');
INSERT INTO merchants (id, name, category_id) VALUES (20, 'Mavi', 2), (21, 'FLO', 2);

-- Campaigns shaped like the real ones, all in December 2026 but the last one.
INSERT INTO campaigns (id, bank_id, title, merchant_id, category_id, reward_calc, payout,
                       reward_value, min_spend, min_spend_per_transaction, max_reward,
                       installments, channel, starts_at, ends_at, source_url, requires_enrollment)
VALUES
    -- Mavi-shaped: 300 TL in points from 3,000 TL, 500 TL from 5,000 TL, World only.
    (100, 1, 'Mavi''de 500 TL''ye varan puan', 20, NULL, 'fixed', 'points', 300, 3000, TRUE, 500,
     NULL, 'any', '2026-12-01', '2026-12-31', 'https://example.com/mavi', TRUE),
    -- 10% cashback on clothing in store, at most 150 TL, Akbank cards.
    (101, 2, 'Giyimde %10 nakit iade', NULL, 2, 'percent', 'cashback', 10, NULL, NULL, 150,
     NULL, 'in_store', '2026-12-01', '2026-12-31', 'https://example.com/giyim', FALSE),
    -- Amazon-shaped installments at FLO online: 3 from 3,000 TL, 6 from 6,000 TL, Wings only.
    (102, 2, 'FLO''da peşin fiyatına 6 taksit', 21, NULL, NULL, NULL, NULL, 3000, TRUE, NULL,
     3, 'online', '2026-12-01', '2026-12-31', 'https://example.com/flo', FALSE),
    -- Ended in November: never shown in December.
    (103, 1, 'Mavi''de kasım fırsatı', 20, NULL, 'fixed', 'points', 1000, NULL, NULL, NULL,
     NULL, 'any', '2026-11-01', '2026-11-30', 'https://example.com/mavi-kasim', FALSE);

INSERT INTO campaign_tiers (campaign_id, min_spend, reward_value, installments)
VALUES (100, 5000, 500, NULL), (102, 6000, NULL, 6);

INSERT INTO campaign_cards (campaign_id, card_id, bank_id)
VALUES (100, 10, 1), (101, 11, 2), (101, 12, 2), (102, 11, 2), (103, 10, 1);

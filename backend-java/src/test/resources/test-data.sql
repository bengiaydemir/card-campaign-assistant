-- Catalog rows for the integration tests, loaded after schema.sql. Ids are explicit so the
-- tests can name them; the app can only read, so every test shares these rows safely.
INSERT INTO banks (id, name) VALUES (1, 'Yapı Kredi'), (2, 'Akbank');
INSERT INTO cards (id, bank_id, name) VALUES (10, 1, 'World'), (11, 2, 'Wings'), (12, 2, 'Axess');
INSERT INTO categories (id, name) VALUES (1, 'Market'), (2, 'Giyim');
INSERT INTO merchants (id, name, category_id) VALUES (20, 'Mavi', 2), (21, 'FLO', 2);

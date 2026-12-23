# backend-java

The recommendation engine in plain Java, and a read-only Spring Boot API over the same
PostgreSQL database as the Python app in [`backend/`](../backend).

| Package | What it is |
|---|---|
| `com.cardcampaign.engine` | The engine, ported from `backend/app/engine`: plain Java 25, no framework, no database. |
| `com.cardcampaign.catalog` | `GET /api/v1/categories`, `/merchants`, `/cards`: the same JSON as the Python API. |

## Read-only by design

The service connects as `campaigns_reader`, a role the Python provisioning creates only when
`DB_READER_PASSWORD` is set. Three layers stop a write:

1. The role can only `SELECT`, and only from the catalog and campaign tables: not `users`,
   not `user_cards`, not a table added later (integration tests in
   `backend/tests/integration/test_provision_db.py`).
2. The role's sessions are read-only by default.
3. The connection pool marks every connection read-only, and the driver enforces it even in
   autocommit mode (`readOnlyMode=always`).

There is also nothing in the code to call: the entities are `@Immutable`, and the repository
extends Spring Data's bare `Repository`, so it has no `save` or `delete`. The schema belongs to
the Python app's Alembic migrations; Hibernate only validates it (`ddl-auto: validate`) and
refuses to start on a mismatch.

## Build and test

Needs JDK 25 and Docker (the integration tests start PostgreSQL with Testcontainers). No
global Maven is needed: the wrapper downloads a pinned version and checks its SHA-256.

```bash
./mvnw verify          # Windows: .\mvnw.cmd verify
```

The test database is built from `src/test/resources/schema.sql`, the Alembic migrations
rendered as SQL. CI fails when it is out of date. After a new migration, regenerate it from
`backend/`:

```bash
uv run alembic upgrade head --sql 2>/dev/null | tr -d '\r' > ../backend-java/src/test/resources/schema.sql
```

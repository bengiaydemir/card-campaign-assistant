# Card Campaign Assistant

[![CI](https://github.com/bengiaydemir/card-campaign-assistant/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/bengiaydemir/card-campaign-assistant/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Turkish banks run a large number of credit card campaigns, and keeping track of them is hard.
This app looks at the cards a user owns and recommends the **most rewarding merchant + card
combination** for a purchase.

> *"FLO'dan 3.000 TL'lik ayakkabı alacağım."* (I'll buy shoes at FLO for 3,000 TL.)
> → **FLO + İş Bankası Maximum:** 300 TL in MaxiPuan points (min. spend 2,500 TL, valid until 31 December)

| Ask by form or in a sentence | Get the best card first, and what a little more spending unlocks |
|---|---|
| ![The search page: a form and a free-text box with "Amazon'dan 2.500 TL'lik kulaklık"](docs/images/search.png) | ![Results: 2 interest-free installments with İş Bankası Maximum online, 3 installments for 500 TL more, nothing in store](docs/images/results.png) |

![The wallet: the cards the user carries, each with a remove button](docs/images/wallet.png)

*The page is in Turkish, like the campaigns it compares. Recommendations use only the cards in
the user's wallet.*

## Highlights

- **A real rules engine:** discounts, points and cashback, interest-free installments, minimum
  spend, reward caps, tiered rewards and "spend a little more" suggestions, calculated in kuruş
  on real campaigns from four Turkish banks.
- **Free text with a local LLM:** an optional Ollama model, or a rule-based parser, turns a
  sentence into a purchase. Its answer is untrusted: checked against the catalog and grounded
  in the text, so a prompt injection cannot reach past four validated fields.
- **Secure by design:** a STRIDE [threat model](docs/threat-model.md), three least-privilege
  database roles, Argon2id passwords, short-lived JWTs, rate limiting, a strict CSP and an
  audit log.
- **Tested and scanned on every push:** pytest (500+ tests, 97% coverage, integration tests
  against PostgreSQL), mypy strict and Ruff, plus gitleaks, pip-audit, Grype and zizmor.
- **Runs with one command:** multi-stage, non-root Docker images; Compose with one-shot
  provisioning and migration services; also runs without Docker.

## How it works

1. Optionally, a local LLM turns a free-text request into structured data (amount, merchant or category, channel); a form does the same without it.
2. Active campaigns on the user's cards are matched against those merchants and categories.
3. The real benefit of each option is calculated (discount/points, minimum spend, cap, channel, dates).
4. Options are ranked and returned with the reasoning behind them.

The project is built **secure by design**: see [Security](#security) and the
[threat model](docs/threat-model.md).

## Status

| Stage | Scope | Status |
|---|---|---|
| 0 | Repo skeleton, Docker, CI, health checks, security baseline | ✅ |
| 1 | Data model, real seed data, recommendation engine, recommendation and catalog endpoints | ✅ |
| 2 | Users, JWT login, each user's own cards, rate limiting | ✅ |
| 3 | LLM adapter: free text → structured purchase (rule-based mock + local Ollama model) | ✅ |
| 4 | Simple one-page frontend | ✅ |
| 5 | Java port: the engine in plain Java, and a read-only Spring Boot API over the same database ([`backend-java/`](backend-java)) | ✅ |

**Future work** (designed, not scheduled): a worker that collects campaign pages and extracts
their rules with the LLM (SSRF and robots.txt controls are in the
[threat model](docs/threat-model.md)), and reminders before campaigns expire.

## Architecture

```mermaid
flowchart LR
    user([Browser]) -->|page| web
    user -->|HTTP / JSON + JWT| api

    subgraph docker[docker compose]
        web["web<br/>nginx: static page"]
        api["api<br/>FastAPI + Uvicorn"]
        worker["worker<br/>campaign collection"]
        dbinit["db-init<br/>roles + databases<br/>(one-shot)"]
        migrate["migrate<br/>alembic upgrade head<br/>(one-shot)"]
        db[("db<br/>PostgreSQL 18")]
        ollama["ollama<br/>local model<br/>(optional profile)"]
        apijava["api-java<br/>Spring Boot, read-only<br/>(optional profile)"]
    end

    api -->|app role| db
    apijava -->|reader role| db
    worker -->|app role| db
    dbinit -->|admin role| db
    migrate -->|migrator role| db
    worker -.->|later stage| banks[[Bank campaign pages]]
    api -.->|free text only| ollama
```

**Startup order:** `db` becomes healthy → `db-init` creates/updates the roles and databases →
`migrate` upgrades the schema → `api` and `worker` start. `web` needs nothing: it serves
files, and the page calls the API from the browser.

### Layers (`backend/app`)

| Folder | Responsibility |
|---|---|
| `api/` | HTTP layer: routers and dependencies. No business logic. |
| `services/` | Orchestration of business logic. |
| `repositories/` | Database access; every query lives here. |
| `models/` | SQLAlchemy ORM models. |
| `schemas/` | Pydantic request/response schemas (independent of the ORM). |
| `core/` | Settings, logging, error handling, security headers, password hashing, access tokens, rate limits. |
| `db/` | Engine, session, declarative base, role provisioning. |
| `worker/` | Background process (same image as the API, separate container). |
| `engine/` | Recommendation/calculation engine: framework-free, pure Python. |
| `llm/` | Free text → structured purchase: the parser contract, a rule-based mock and the Ollama adapter. Nothing else knows which provider runs. |

## Getting started

The project runs in two ways. The code is identical in both; only the source of the settings
changes: in Docker the environment variables come from the compose file, locally from the
`.env` file in the repo root.

| | With Docker | Locally (without Docker) |
|---|---|---|
| When | Closest to production, one-command setup | Fast iteration, IDE debugger |
| Requirements | Docker Desktop | uv, PostgreSQL 18 |
| Database | `db` container (persisted in a volume) | PostgreSQL installed on the machine |

### With Docker

Requirements: [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Compose v2.24+).

```bash
cp .env.example .env      # adjust values if needed
docker compose up --build
```

| URL | Description |
|---|---|
| http://localhost:8000/health | Liveness: is the process up |
| http://localhost:8000/health/ready | Readiness: is the database reachable |
| http://localhost:8000/docs | OpenAPI / Swagger (disabled in production) |
| http://localhost:3000 | The app: sign up, add the cards you carry, then ask by form or in a sentence |

`docker compose up` also loads `compose.override.yaml` automatically: the code is bind-mounted
and the api and worker restart on changes (hot reload). To run the production-like image
without bind mounts: `docker compose -f compose.yaml up --build`.

To load the development seed data (real campaigns from `backend/seed/*.yaml`, read by hand
from the banks' pages; they expire): `docker compose run --rm api python -m app.db.seed`. It
runs as the app role, can be repeated safely and never deletes anything. The production image
does not contain the seed files.

**The Java service** (optional): `docker compose --profile java up --build` also starts
`api-java` on http://localhost:8081, the same catalog and recommendation endpoints served by
Spring Boot. It connects as `campaigns_reader`, a role that can only read the catalog and
campaign tables, so it needs `DB_READER_PASSWORD` in `.env` (set in `.env.example`). See
[`backend-java/README.md`](backend-java/README.md).

### Locally (without Docker)

Requirements: [uv](https://docs.astral.sh/uv/) and [PostgreSQL 18](https://www.postgresql.org/download/).
No separate Python install is needed: `uv` reads `.python-version` and downloads Python 3.12 itself.

```bash
cp .env.example .env                       # DB_HOST defaults to localhost
cd backend
uv sync                                    # virtualenv + dependencies (exactly as in uv.lock)
uv run python -m app.db.provision          # roles + dev and test databases (idempotent)
uv run alembic upgrade head                # applies migrations as the migrator role
uv run python -m app.db.seed               # optional: real campaigns from backend/seed (idempotent)

# Each in its own terminal:
uv run uvicorn --factory app.main:create_app --reload   # API: http://localhost:8000
uv run python -m app.worker.main                        # worker
```

Provisioning connects as the PostgreSQL superuser (`DB_ADMIN_USER`, default `postgres`). For
a local install you can leave `DB_ADMIN_PASSWORD` out of `.env`: it is then asked for
interactively and never stored. Running it again re-syncs passwords and grants with `.env`.

> The Docker `db` container also publishes port 5432. To run both side by side, change
> `DB_HOST_PORT` in `.env` (e.g. to 5433).

### Using the API

Sign up, log in, add the cards you carry; recommendations then compare only those cards.
The catalog is public; everything else needs the access token from login (valid 15 minutes).

| Endpoint | Returns |
|---|---|
| `GET /api/v1/categories`, `/merchants`, `/cards` | What a request can refer to, sorted by name |
| `POST /api/v1/auth/register`, `/auth/login` | A new account; an access token |
| `GET /api/v1/auth/me` | The account the token belongs to |
| `GET /api/v1/me/cards`, `PUT` / `DELETE /api/v1/me/cards/{card_id}` | Your wallet (at most 20 cards) |
| `POST /api/v1/recommendations` | The campaigns a purchase earns with your cards, best first, and the ones a little more spending would unlock |
| `POST /api/v1/recommendations/text` | The same, with the purchase in words; says how the text was read |

```bash
API=http://localhost:8000/api/v1
curl -X POST $API/auth/register -H 'content-type: application/json' \
  -d '{"username": "ayse_1", "password": "correct horse battery"}'
TOKEN=$(curl -s -X POST $API/auth/login -H 'content-type: application/json' \
  -d '{"username": "ayse_1", "password": "correct horse battery"}' | jq -r .access_token)
curl -X PUT $API/me/cards/8 -H "Authorization: Bearer $TOKEN"
curl -X POST $API/recommendations -H "Authorization: Bearer $TOKEN" \
  -H 'content-type: application/json' \
  -d '{"amount": "5000", "channel": "online", "merchant_id": 1}'
```

An offer can give a reward in TL (`reward` with its `payout`: discount, cashback or points),
interest-free installments (`installments`, "peşin fiyatına 6 taksit"), or both. Money is
sent as a string (`"300.00"`), so no client turns it into a float.

**Free text.** `{"text": "Mavi'den 1.500 TL'lik kot pantolon"}` returns `understood` (amount,
channel, merchant, category) and one result per channel: the one the text names, or both
online and in store when it names none. A text without an amount, or without a merchant or
category from the catalog, gets a 422 rather than a guess. By default (`LLM_PROVIDER=mock`) a
rule-based parser reads simple texts. For a real model, kept on your machine:

```bash
docker compose --profile llm up -d                    # starts the optional ollama service
docker compose exec ollama ollama pull gemma3:4b      # once, about 3.4 GB
# then set LLM_PROVIDER=ollama in .env and restart the api
```

Smoke test with `gemma3:4b` on a CPU, against the real catalog: 8 of 10 Turkish sentences
fully right, about 15 seconds each; the other two differed only in the channel, which then
means both are compared. Two problems it found are fixed in code: offered `null` for the
amount, the model chose it every time (the amount is now a number, 0 meaning "no price"), and
it once answered with a real merchant the text never named (merchants must now be named in
the text). A prompt-injection attempt in one of the sentences changed nothing.

**How options are ranked:** the larger reward first; on an equal reward, more installments,
then the payout closest to cash (discount, cashback, points). Offers that only give
installments come after every reward, the most installments first. Installments are never
converted into TL: that would need an interest rate the app does not know. Tiered campaigns
("3.000 TL'ye 300 TL, 5.000 TL'ye 500 TL") pay the highest step reached. A **near miss** is a
campaign, or its next step, that is less than 25% of its minimum away.

### Tests and quality checks

```bash
# In Docker (recommended): migrates the separate <DB_NAME>_test database, then runs pytest
docker compose run --rm test

# Or locally, against a provisioned database
cd backend
uv run ruff check . && uv run ruff format --check .
uv run mypy app tests alembic/env.py
uv run alembic -x target=test upgrade head
uv run pytest
uv run pytest -m "not integration" --no-cov   # quick run, no database needed
```

The `test` service is the only container with every database credential (provisioning and
migration tests need them). The `api` container keeps only the app role, as in production.

Pre-commit hooks: `cd backend && uv run pre-commit install --config ../.pre-commit-config.yaml`

### Migrations

```bash
docker compose run --rm migrate alembic revision --autogenerate -m "add campaign tables"
docker compose run --rm migrate
```

## Tech stack

Python 3.12 · FastAPI · Pydantic v2 · pydantic-settings · SQLAlchemy 2 (async) + asyncpg ·
Alembic · PostgreSQL 18 · uv · Ruff · mypy (strict) · pytest + pytest-asyncio + coverage ·
pre-commit · Docker (multi-stage) · GitHub Actions · Dependabot · gitleaks · pip-audit ·
Grype · zizmor · frontend: plain HTML, CSS and JavaScript (no build step, no npm) served by
unprivileged nginx · Java service: Java 25 · Spring Boot 4 (Web MVC, Data JPA, Validation,
Actuator) · Hibernate 7 · HikariCP · Maven Wrapper · JUnit + AssertJ · Testcontainers

## Design decisions

- **Dependency management with uv.** `uv.lock` gives reproducible installs and uv is many times faster than pip/Poetry. The Docker build uses the same lockfile (`uv sync --frozen`), so the local environment, CI and the image all run identical versions.
- **Application factory (`create_app`).** There is no module-level global `app`. The engine and settings live on `app.state`, so every test can build an isolated app with its own settings.
- **Separate liveness and readiness.** `/health` does not touch the database, so a database outage never makes the orchestrator restart a healthy API container. `/health/ready` reports whether the app can serve traffic.
- **Three database roles.** The API and worker connect as an app role that can only read and write rows. Schema changes run as a separate migrator role that owns the schema, and the superuser is used only by the one-shot provisioning job. An SQL injection in the API therefore cannot change the schema, read other databases or run OS commands, and integration tests assert exactly that.
- **Provisioning and migrations as one-shot services.** Running them in the API entrypoint would give the API container more powerful credentials and let several replicas race on the same migration. With `service_completed_successfully` the API never starts against an outdated schema. Provisioning is idempotent, so it runs on every start and keeps roles in sync with `.env`.
- **One image, separate containers for API and worker.** Models and code are shared, but slow scraping and LLM jobs can never block API requests. When Playwright is added, the worker gets its own build target so the API image stays small.
- **Multi-stage Dockerfile.** The final image contains no uv, pip, compilers or dev tools. It runs as a non-root user (UID 1000), the code is owned by root, and there is a healthcheck. The dependency layer is copied before the code, so a code change does not reinstall packages.
- **Separate test database.** Tests always connect to `<DB_NAME>_test` and never touch development data. Simpler than Testcontainers, because no Docker socket is needed inside the container. In CI the same database runs as a GitHub Actions service container.
- **Runs with and without Docker.** The app reads its settings only from environment variables and does not know where it runs (12-factor). Docker provides a production-like environment and the path to deployment; running locally gives fast iteration and a debugger. The same provisioning module serves Docker, CI and local setups.
- **PostgreSQL 18.** Mature (several patch releases) and supported until 2030; brings native `uuidv7()` for time-ordered primary keys, asynchronous I/O and SCRAM-only password authentication by default.
- **A frontend without a build step.** One HTML page, one stylesheet and one script, served as static files by nginx. No framework and no npm packages means no JavaScript supply chain to audit, and a strict CSP is easy to keep: there is no inline code to allow. The page talks to the API from the browser with the bearer token, so the API needs no cookies and no CSRF protection.
- **Windows compatibility.** `.gitattributes` enforces LF line endings (shell scripts with CRLF fail inside Linux containers). Docker Desktop does not forward file-change events into containers, so hot reload uses polling.

## Security

Threats are identified before each stage and the controls ship with the feature, not after
it. The full analysis (data flows, trust boundaries, STRIDE, accepted risks) is in
[docs/threat-model.md](docs/threat-model.md); how to report a vulnerability is in
[SECURITY.md](SECURITY.md).

### In place (Stage 0)

| Area | Control | Threat it addresses |
|---|---|---|
| Configuration | No default passwords; `SecretStr` masks them in logs and reprs | Secrets in code, secrets leaking into logs |
| Configuration | In production the app refuses to start with a placeholder or short (< 16 chars) password, or with non-HTTPS CORS origins | Shipping development defaults to production |
| CORS | Explicit origins only (`*` and `null` are rejected at startup); credentials disabled | Cross-site requests from a victim's browser |
| HTTP | `nosniff`, `X-Frame-Options: DENY`, `CSP: default-src 'none'`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`; HSTS in production | MIME sniffing, clickjacking, personal data cached in shared caches |
| HTTP | No `Server` header (uvicorn `--no-server-header`); Swagger/OpenAPI disabled in production | Fingerprinting and attack-surface discovery |
| Errors | Unhandled exceptions return a fixed generic message; details go only to server logs | Information disclosure via stack traces |
| Database | App / migrator / admin roles; the app role has DML only, no DDL, no superuser (tested) | SQL injection escalating to schema changes or OS commands |
| Database | Credentials handed out per container; api and worker never see migrator or admin passwords | A compromised app process reusing stronger credentials |
| Database | `statement_timeout` and `idle_in_transaction_session_timeout` on the app role | Runaway or malicious queries holding the database |
| Database | PostgreSQL 18 with SCRAM-SHA-256 password authentication | Password hash replay (MD5 is deprecated in PG 18) |
| Containers | Non-root user, `cap_drop: ALL`, read-only root filesystem (`/tmp` as `noexec` tmpfs), `no-new-privileges`, PID limit; database keeps only five capabilities | Post-exploitation: persistence, privilege escalation, fork bombs |
| Containers | Code owned by root in the image; no pip, uv or compilers at runtime | Code tampering, tools for an attacker |
| Network | Published ports bound to `127.0.0.1` only (Docker defaults to `0.0.0.0`) | Exposing the API/database to the local network |
| Supply chain | Actions pinned to commit SHAs, images to digests, tools to exact versions; Dependabot with a 7-day cooldown | Moved tags (e.g. tj-actions), freshly published malicious releases |
| Supply chain | CI: gitleaks (full history), pip-audit, Grype image scan, zizmor; read-only `GITHUB_TOKEN`, no persisted credentials | Leaked secrets, vulnerable dependencies and images, insecure workflows |
| Code | Ruff `S` (bandit) rules, mypy strict, gitleaks in pre-commit | Common insecure patterns, type confusion, secrets before commit |

### In place (Stage 1)

| Area | Control | Threat it addresses |
|---|---|---|
| Campaign data | CHECK constraints in the database: one target, positive amounts, percent ≤ 100, a reward given in full or not at all, 2–36 installments, a campaign that gives nothing is impossible | Wrong rules leading to wrong advice, whatever path writes the row (defence in depth) |
| Campaign data | Composite foreign keys: a campaign can only be linked to its own bank's cards | Cross-bank data mix-ups |
| Campaign data | Seed files validated by Pydantic (unknown keys refused, rules across tier rows, names resolved) before one transaction writes them; the loader never deletes | Silent typos, half-loaded data |
| Campaign data | `source_url` must be `https://` (database and seed) | A `javascript:` or `data:` link reaching a browser (stored XSS) |
| Campaign data | Every campaign keeps its source URL | Untraceable rules: each one can be checked against the bank's page |
| API input | Strict request schemas: unknown fields refused, bounded amount, ids within PostgreSQL `int4` | Mass assignment, oversized work per request, driver errors surfacing as 500s |
| API input | The merchant's category is read from the database, never from the client | A request pairing a merchant with a category it does not belong to |
| API errors | An unknown merchant is a 422 shaped like any validation error, saying nothing about the database | Enumeration and information disclosure |
| Containers | CI rebuilds the image's base and runtime stages without cache, so every image gets the day's Debian security updates | A cached layer silently shipping CVEs fixed since |

### In place (Stage 2)

| Area | Control | Threat it addresses |
|---|---|---|
| Accounts | Username and password only, no email or real name; usernames lower-case ASCII (checked by the database too) | Personal data in a leak; look-alike accounts ("Ali", "ali", Cyrillic "а") |
| Passwords | Argon2id (RFC 9106 low-memory profile, per-hash salt), 15–128 characters with no composition rules (NIST SP 800-63B); a CHECK constraint makes a plain password impossible to store; old hashes upgraded at login | Offline cracking of a leaked table; predictable passwords |
| Login | One answer for an unknown username and a wrong password, and the same Argon2 work for both (a dummy hash) | Username enumeration through messages or response times |
| Tokens | HS256 access tokens valid 15 minutes, carrying only the user id; the algorithm is pinned and `sub`, `iat`, `exp` are required | Forged tokens (`alg: none`, algorithm confusion); long-lived stolen tokens |
| Tokens | Signing key from `JWT_SECRET`, at least 32 characters, given only to the API container (not the worker or the database jobs); the `.env.example` placeholder is refused in production | Key reuse or leakage; minting tokens from a compromised worker |
| Tokens | The user is loaded from the database on every request | A deleted account's tokens keep working until they expire |
| Own cards | No user id in any path; every wallet query filters on the user from the token; tested across two users | IDOR: reading or changing another user's cards |
| Own cards | Recommendations compare only the user's cards; the request cannot name cards | Choosing cards one does not carry |
| Own cards | At most 20 cards per wallet, the user's row locked while adding | Oversized work per recommendation; a race past the limit |
| Rate limits | Login 10/min and registration 5/h per client address, recommendations 60/min per user; 429 with `Retry-After`; checked before any password hashing | Online password guessing, mass sign-ups, CPU and memory exhaustion through Argon2 |
| Rate limits | IPv6 clients counted per /64; the counter table is bounded (expired keys swept, new keys refused past 100,000) | Rotating addresses to dodge the limit; memory exhaustion of the limiter itself |
| Audit log | One JSON line per registration, login (with the real failure reason, which the client never sees), rate-limit refusal and wallet change, on the `app.audit` logger to stdout; never passwords, tokens or hashes; every value JSON-escaped | Untraceable account takeover or credential stuffing; log injection forging records; an SQL injection erasing its traces (the log is not in the database) |

**Behind a reverse proxy:** the rate limits key on `request.client`, which uvicorn takes from
`X-Forwarded-For` only when the request comes from a trusted proxy. Set uvicorn's
`FORWARDED_ALLOW_IPS` to the proxy's address; otherwise every user appears as the proxy and
they all share one limit.

### In place (Stage 3)

| Area | Control | Threat it addresses |
|---|---|---|
| Prompt | Fixed system prompt; the user's text only inside `<purchase>` tags, with `<` and `>` replaced so it cannot close them; the prompt says the text is data, never instructions | Prompt injection taking over the task |
| Model | No tools, no database, no network: it can only fill four fields; its answer is never executed or rendered as HTML | An obeyed injection doing anything beyond a wrong answer |
| Output | JSON schema sent with the request (catalog names as enums), then validated again as a strict Pydantic model: unknown fields, sub-kuruş or out-of-range amounts refused; amounts parsed as `Decimal` | Malformed or implausible output reaching the engine |
| Output | Names matched exactly against the catalog in code (the enum is not trusted as a guarantee); a merchant must be named in the user's text; a missing amount or target is a 422, never a guess | A model inventing a merchant or a value: wrong advice that looks right |
| Transparency | The response says how the text was read (`understood`) | A misreading, or an injection that changed the answer, going unnoticed |
| Privacy | Only the text and catalog names reach the parser, never the user, wallet or account (tested); the model runs locally; the text is never logged (tested) | Personal data leaking to a provider or into logs |
| Availability | Text limited to 500 characters; 10 requests a minute per user, checked before the model runs; timeout and output-token cap; a failing model is a 503 with a fixed message, the cause only in the server log; no database connection is held while the model runs (tested); the core endpoints never depend on the model | CPU exhaustion, a slow or broken model taking the service down (also by using up the connection pool), error details leaking |
| Configuration | Provider URL from configuration only, `http(s)` only, no redirects followed; Ollama image pinned by digest, no published port, same container hardening plus a memory limit | SSRF; a compromised or runaway model container |

### In place (Stage 4)

| Area | Control | Threat it addresses |
|---|---|---|
| XSS | Data from the API is written with `textContent` only: no `innerHTML`, `eval` or inline code; CI fails if any appears | Stored or reflected XSS through campaign titles, usernames or error messages |
| XSS | CSP `default-src 'none'`, scripts and styles from the page's own origin only, `connect-src` limited to the API's origin, `base-uri 'none'`, `form-action 'none'` | An injected script running, loading code or sending data elsewhere |
| Tokens | The access token lives in a JavaScript variable only: never in `localStorage`, `sessionStorage` or a cookie (checked in a browser by hand; not in CI); a reload signs the user out; a 401, or a sign-in that fails halfway, drops it | A token read from storage by injected script or a shared computer; CSRF (no cookie is ever sent) |
| Links | A terms link is made only for an `https:` URL, opened with `rel="noopener noreferrer"` | `javascript:` links (on top of the database check); the bank's page controlling ours through `window.opener`; leaking the page address |
| Money | Amounts shown from the decimal strings the API sends, never through floats | Rounding errors in the advice shown |
| HTTP | `frame-ancestors 'none'` and `X-Frame-Options: DENY`, `nosniff`, `no-referrer`, `Cross-Origin-Opener-Policy`, `Permissions-Policy`, `no-store`; GET and HEAD only; `Server` without a version (checked in CI) | Clickjacking, MIME sniffing, fingerprinting, cached personal data |
| Containers | nginx as UID 101 with a read-only root filesystem, `cap_drop: ALL`, `no-new-privileges`; the files owned by root; the day's Alpine security updates installed at every build, scanned by Grype in CI | A compromised web server changing the page or escalating; known CVEs in the base image |

### Known limitations

- **Seed data expires.** The campaigns are real and were read by hand from the banks' pages;
  most end on 31 December 2026 and must then be replaced. There is no collector yet (see
  future work).
- **"+N taksit" offers are not stored.** Their total depends on the merchant's usual number of
  installments, which the app does not know. Only "peşin fiyatına N taksit" offers are.
- **A cumulative minimum ("toplamda") is checked against one purchase.** The app does not know
  earlier purchases yet, so it never promises a reward that depends on them.
- **Ambiguous terms are stored at their best.** "2 veya 3 taksit" is stored as 3, "8 aya varan
  taksit" as 8; the source link lets the user check.
- **No password reset.** There is no email address to send a reset link to (data
  minimisation); a forgotten password means a new account.
- **No logout or token revocation.** There is no refresh token and no server-side token list:
  logging out means the client drops the token, and a stolen token works until it expires
  (at most 15 minutes) unless the account is deleted.
- **Registration tells whether a username is taken.** Unavoidable without an email address to
  confirm through; registration is rate limited instead.
- **Rate limits are per process.** Counters live in memory: with several instances or workers
  each counts on its own, and a restart resets them. A shared store (Redis) would fix that.
- **No login lockout per account.** Limits are per address only: a per-account limit would let
  anyone lock a victim out, and with 15+ character passwords online guessing gets nowhere.
- **Audit log retention is up to the deployment.** Audit records hold client addresses and
  usernames (personal data under KVKK/GDPR): the log system they are shipped to must keep
  them only for a limited time. Rejected access tokens are not recorded (too noisy to be
  useful at this size).
- **The local model is slow and only lightly measured.** About 15 seconds a sentence on a
  CPU, and the prompt was checked on 10 sentences only. The form-based endpoint stays the
  main path; free text is an extra.
- **An injection can still change the model's answer.** The controls bound what it can do
  (four checked fields, shown back as `understood`), not whether the model is fooled.
- **Ollama does not document that it enforces `enum` in the schema.** Catalog names are
  therefore checked again in code; the schema only guides the model.
- **A reload signs the user out.** The price of keeping the token out of storage. An HttpOnly,
  `SameSite=Strict` cookie set by the API would survive reloads and hide the token from
  scripts, but needs CSRF protection and a same-site deployment: future work.
- **Lists do not sort by Turkish rules.** The database orders names by its collation:
  "İş Bankası" comes after "Yapı Kredi", and "adL" after "Sportive".
- **Error messages from the API are in English** while the page is in Turkish.
- **Left out on purpose:** app-only extras ("+50 TL with BonusFlaş"), "first purchase only" and
  "once per day" rules. Every offer links to its full terms.

## Disclaimer

This is an independent personal project. It is not affiliated with, endorsed by or sponsored
by any bank, card program or merchant named in it; their names and trademarks belong to
their owners. Campaign data in `backend/seed/` was read by hand from the banks' public
campaign pages (each campaign links to its source), may be out of date, and is not financial
advice: check the bank's own terms before you buy.

## License

[MIT](LICENSE). The seed data is factual campaign information from the banks' public pages
and stays subject to their terms.

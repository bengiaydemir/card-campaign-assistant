# Threat model

A living document, updated at the end of every stage. Method: data-flow diagram with trust
boundaries, then STRIDE per element. Each threat has a status: **Done** (implemented and
tested), **Planned** (designed for a specific stage) or **Accepted** (residual risk, with the
reason).

*Last updated: Stage 4 (a one-page frontend served by nginx, calling the API from the browser).*

## 1. System overview

The user describes a purchase in a form, or in free text that a local LLM (optional) turns
into the same structured fields; the recommendation engine matches it with active campaigns on the user's cards and ranks the
options. Campaigns are real ones, read by hand from the banks' pages and loaded from seed
files. A background worker that collects campaign pages and turns their text into rules with
the LLM is future work: its threats are kept below so the design is ready, marked
**Future work**.

```mermaid
flowchart LR
    browser([Browser])
    subgraph host[Docker host]
        web["Web (nginx, static files)"]
        api[API]
        worker[Worker]
        jobs["db-init, migrate<br/>(one-shot jobs)"]
        db[(PostgreSQL)]
    end
    llm[[LLM provider]]
    banks[[Bank campaign pages]]
    ci[[GitHub Actions / registries]]

    browser -- "TB1: page" --> web
    browser -- "TB1: HTTPS, JWT" --> api
    api -- "TB2: app role" --> db
    worker -- "TB2: app role" --> db
    jobs -- "TB2: admin / migrator role" --> db
    api -- "TB3: prompts" --> llm
    worker -- "TB3: prompts" --> llm
    worker -- "TB4: HTTP fetch" --> banks
    ci -. "TB5: code, images, packages" .-> host
```

### Trust boundaries

| ID | Boundary | What crosses it |
|---|---|---|
| TB1 | Internet → API and web | Untrusted requests: credentials, tokens, free-text purchase descriptions; requests for the page. Back to the browser: data that the page must never treat as code |
| TB2 | Processes → database | SQL with a role whose privileges depend on the process |
| TB3 | App → LLM provider | Prompts containing user text or scraped text; model output coming back is untrusted |
| TB4 | Worker → bank websites | Untrusted HTML/text from third parties |
| TB5 | Supply chain → build/runtime | Third-party actions, base images, Python packages |

## 2. Assets

| Asset | Why it matters | Sensitivity |
|---|---|---|
| User account credentials and tokens | Account takeover | High |
| A user's card portfolio and purchase intents | A financial profile of a real person (personal data under KVKK/GDPR) | High |
| Integrity of campaign rules | Wrong rules mean wrong recommendations and real financial loss for users | High |
| Database credentials (app, migrator, admin) | Lead to data theft or tampering | High |
| Token signing key (`JWT_SECRET`) | Whoever holds it can mint a token for any user | High |
| Model capacity (local CPU now; API key and quota with a hosted provider) | Denial of service; cost abuse with a hosted provider | Medium |
| Availability of the API | Core function | Medium |

## 3. Threats and controls (STRIDE)

### API (TB1)

| STRIDE | Threat | Control | Status |
|---|---|---|---|
| S | Credential stuffing / brute force on login | Login limited to 10 attempts a minute per client address (IPv6 per /64); passwords of 15+ characters; Argon2id hashes; one error message for every failure. No per-account limit: it would let anyone lock a victim out | Done |
| S | Username enumeration on login, through messages or timing | Same 401 for an unknown username and a wrong password; an unknown username is checked against a dummy Argon2 hash, so both cost the same time | Done |
| S | Username enumeration on registration | A taken name gets a 409: unavoidable without an email address to confirm through. Registration limited to 5 an hour per client address | Accepted |
| S | Forged JWT (`alg: none`, algorithm confusion, tampered claims) | HS256 pinned on decode, never taken from the token's header; `sub`, `iat`, `exp` required; `sub` must be an ASCII integer. Tested with each forgery | Done |
| S | Weak or leaked signing key | `JWT_SECRET` from the environment, at least 32 characters (RFC 7518), the `.env.example` placeholder refused in production; only the API container receives it | Done |
| S | Stolen access token | Valid 15 minutes and carries only the user id; HTTPS and `no-store` responses (TB1). No refresh token, no revocation list: a stolen token works until it expires | Accepted (short lifetime) |
| S | Token of a deleted account | The user is loaded from the database on every request; a missing user gets the same 401 | Done |
| T | Tampered input (mass assignment, type confusion) | Pydantic schemas with explicit fields for every request, unknown fields refused; ORM models never bound to input | Done |
| T | A request pairs a merchant with another category to reach its campaigns | The category is read from the merchant's row, never taken from the client | Done |
| R | User denies an action; logins and wallet changes untraceable | Audit log on `app.audit`: one JSON line per registration, login (with the real failure reason), rate-limit refusal and wallet change, with user, client address and UTC time; never passwords, tokens or hashes (tested) | Done |
| T | Log injection: a value forges or hides audit records | Each record is one `json.dumps` line with `ensure_ascii`: newlines, control characters and Unicode line separators are escaped (tested); usernames are `[a-z0-9_]` besides | Done |
| T / R | An attacker with database access erases the audit trail | Audit records go to stdout and the log system, never to the database the app role can write | Done |
| I | Audit records hold personal data (client addresses, usernames) | Only what an investigation needs; retention is limited by the log system they are shipped to | Accepted (deployment) |
| I | Stack traces or internals in error responses | Generic 500 body, details only in server logs | Done |
| I | Personal data cached by browsers or proxies | `Cache-Control: no-store` on every response | Done |
| I | Fingerprinting and API discovery | No `Server` header; Swagger/OpenAPI disabled in production | Done |
| I | Cross-origin reads from a malicious site | Explicit CORS origins (`*`/`null` rejected at startup), no credentialed CORS, HTTPS-only origins in production | Done |
| I | Clickjacking, MIME sniffing | `X-Frame-Options: DENY`, `CSP: frame-ancestors 'none'`, `nosniff`; HSTS in production | Done |
| D | Oversized requests multiply the work per call | Bounded amount, at most 20 cards per wallet, ids within PostgreSQL `int4` (refused as 422 before any query, not a driver error) | Done |
| D | Endpoints called in a loop to block the service | Login 10/min and registration 5/h per client address, recommendations 60/min per user; 429 with `Retry-After` | Done |
| D | Login used to exhaust CPU and memory (each attempt runs a 64 MiB Argon2 hash) | The rate limit is checked before any hashing; passwords are at most 128 characters | Done |
| D | The rate limiter's own memory exhausted by many addresses | At most `limit` timestamps per key; expired keys swept every window; past 100,000 keys new ones are refused (fail closed) | Done |
| D | Rate limits bypassed with several instances, or by spoofing `X-Forwarded-For` | Counters are per process (one instance for now); `X-Forwarded-For` is trusted only from uvicorn's `FORWARDED_ALLOW_IPS` | Accepted (single instance) |
| D | Free-text endpoint abused to burn the model's capacity or block the service | Text at most 500 characters; 10 requests a minute per user, checked before the model runs; timeout and output-token cap; the core endpoints never call the model | Done |
| I | Error responses reveal what the database holds | An unknown merchant is a 422 shaped like any validation error, with no detail about the database | Done |
| E | Horizontal privilege escalation (IDOR: another user's cards) | No user id in any path; the user always comes from the token, and every wallet query in the repository filters on it; tests with two users reading and deleting across wallets | Done |
| E | A recommendation uses cards the user does not carry | The request cannot name cards (`card_ids` is refused); only the user's wallet is compared | Done |
| E | Running production with development defaults | Startup fails on placeholder/short passwords or non-HTTPS origins in production | Done |

### Frontend (TB1)

The page is plain HTML and JavaScript from the `web` container; the browser calls the API
directly with the bearer token.

| STRIDE | Threat | Control | Status |
|---|---|---|---|
| T / I | XSS: a campaign title, username or error message rendered as HTML runs script and steals the token | Data written with `textContent` only; no `innerHTML`, `eval` or inline code, enforced by a grep in CI; CSP `default-src 'none'` with scripts from the page's own origin only | Done |
| I | Injected script sends data elsewhere | CSP `connect-src` limited to the page and the API's origins; no images or frames from elsewhere | Done |
| I | A token stolen from browser storage, or left behind on a shared computer | Token kept in a variable only, never in storage or cookies (checked in a browser by hand, not in CI); gone on reload or sign-out; 15-minute lifetime | Done |
| S | CSRF: another site makes the browser act as the user | No cookie is ever sent (`credentials: "omit"`; CORS without credentials): a request without the bearer token is anonymous | Done |
| T | Clickjacking: the page framed by another site | `frame-ancestors 'none'`, `X-Frame-Options: DENY` | Done |
| T | A stored link runs script, or the opened bank page controls ours | Links only for `https:` URLs (on top of the database check), `rel="noopener noreferrer"` | Done |
| I | The page address leaks to the bank's site; the server version helps an attacker | `Referrer-Policy: no-referrer`; `Server: nginx` without a version (checked in CI) | Done |
| E | A compromised web server changes the page | nginx as UID 101, read-only root filesystem, files owned by root, `cap_drop: ALL`; GET and HEAD only | Done |
| T | Script injected by a reachable XSS reads the token from memory | CSP and `textContent` make the XSS itself unlikely; an HttpOnly cookie would hide the token from scripts | Accepted |

### Database (TB2)

| STRIDE | Threat | Control | Status |
|---|---|---|---|
| T / E | SQL injection | Parameterised queries via SQLAlchemy; the few DDL statements (provisioning) quote identifiers and literals, with tests | Done |
| E | SQL injection escalates to schema changes, other databases or OS commands (`COPY ... PROGRAM`) | Three roles: the app role has DML only, no DDL, not superuser; verified by integration tests | Done |
| E | App process reads more powerful credentials | Credentials handed out per container; api and worker never receive the migrator or admin password | Done |
| D | Runaway or malicious query holds the database | `statement_timeout` and `idle_in_transaction_session_timeout` on the app role | Done |
| I | Database reachable from the network | No published port in production; loopback-only port in development | Done |
| I | Credential interception between app and database | Traffic stays on the internal Docker network; TLS to the database required when it runs on a separate host | Accepted (single host) |
| S | Password hash replay | SCRAM-SHA-256 authentication (PostgreSQL 18 default; MD5 deprecated) | Done |

### Campaign data

Wrong rules mean wrong advice and real money lost, so every rule is checked twice: by the
seed validation, with readable errors, and by the database, whatever path writes the row.

| STRIDE | Threat | Control | Status |
|---|---|---|---|
| T | Implausible or contradictory rule (negative amount, 150 %, a reward without its type, a campaign that gives nothing, 0 or 99 installments) | CHECK constraints on `campaigns` and `campaign_tiers`; the same rules, and the ones across tier rows (steps rise and give the same kinds of benefit), in the seed validation and again in the engine's types | Done |
| T | A campaign linked to another bank's card | Composite foreign keys including `bank_id`: no value lets the link through | Done |
| T | A typo in a seed file silently ignored or half-loaded | Unknown keys refused; names resolved before writing; one transaction; the loader upserts on natural keys and never deletes | Done |
| T | `javascript:` or `data:` link stored as a campaign source and shown to users (stored XSS) | `source_url` must be `https://`, in the database and the seed | Done |
| R | A rule that cannot be checked | Every campaign keeps its source URL; the seed file records the day it was read | Done |
| T | Stale campaigns recommended | Only campaigns running on the purchase date match; the seed must be refreshed when they expire | Accepted (no collector yet) |

### LLM integration (TB3)

| STRIDE | Threat | Control | Status |
|---|---|---|---|
| T | Prompt injection in user text changes the model's task | Fixed system prompt saying the text is data; the text only inside `<purchase>` tags, `<` and `>` replaced so it cannot close them (tested); the model has no tools, database or network and can only fill four fields | Done |
| T | An obeyed injection, or a plain mistake, yields a wrong answer | Answer constrained by a JSON schema, validated again as a strict Pydantic model; names matched exactly against the catalog; the response shows how the text was read. A fooled model can still pick a wrong amount or catalog name | Accepted (bounded, visible) |
| T | The model invents a merchant that exists in the catalog but not in the text (seen with gemma3:4b: "markette" read as a shoe store) | A merchant is used only if its name starts a word of the user's text; otherwise the category alone is used | Done |
| T | The model fills a missing value instead of leaving it out | A missing amount or target is a 422, never a guess; the amount has no `null` option (small models chose it every time) and 0 stands for "no price" | Done |
| T | Stored prompt injection in scraped campaign text | Same schema validation; extracted rules are bounded (e.g. discount ≤ 100 %, positive amounts) and flagged for review when implausible | Future work |
| I | Personal data sent to a third-party provider | The model runs locally (Ollama); only the text and catalog names reach the parser, never the user, wallet or account (tested) | Done |
| I | Purchase texts (which may hold personal details) kept in logs | The audit record says only the outcome; the text is never logged (tested) | Done |
| I | Provider errors or internals in responses | A failing model is a 503 with a fixed message; the cause goes to the server log only | Done |
| D | Provider slow or down | Timeout (60 s by default) and a cap on answer tokens; failures are a 503; the rule-based mock needs nothing running and is the default; no retries, so a stuck model does not pile up work; the request's transaction ends before the model is called, so waiting texts hold no database connection and cannot use up the pool (tested) | Done |
| S / T | The provider URL pointed at another service (SSRF) or a redirect followed elsewhere | URL only from configuration, `http(s)` only; redirects never followed | Done |
| E | A compromised or runaway model container | Optional `llm` profile; image pinned by digest (a release at least a week old); no published port; `cap_drop: ALL`, `no-new-privileges`, PID and memory limits | Done |

### Campaign collection worker (TB4, future work)

| STRIDE | Threat | Control | Status |
|---|---|---|---|
| S / I | SSRF: a scraped link points to internal services (`db`, cloud metadata) | Allowlist of bank domains; resolve and block private, loopback and link-local addresses; no redirects outside the allowlist | Future work |
| T | Malicious content exploits the parser or headless browser | Run Playwright in a separate, unprivileged container; size and time limits per page | Future work |
| R | Unclear origin of a campaign rule | Raw text, source URL and fetch time stored with every campaign | Future work |
| D | Getting blocked, or overloading bank sites | robots.txt honoured, per-domain rate limit, 2–3 banks only | Future work |

### Containers and host

| STRIDE | Threat | Control | Status |
|---|---|---|---|
| E | Container breakout or privilege escalation after compromise | Non-root user, `cap_drop: ALL`, `no-new-privileges`; database keeps only five capabilities for its entrypoint | Done |
| T | Attacker modifies code or drops tools after compromise | Read-only root filesystem, `noexec` tmpfs for `/tmp`; code owned by root in the image | Done |
| D | Fork bomb | `pids_limit` | Done |
| I | Unneeded tools in the image help an attacker | Multi-stage build without compilers, uv or pip | Done |

### Supply chain and CI (TB5)

| STRIDE | Threat | Control | Status |
|---|---|---|---|
| T | Compromised GitHub Action (moved tag) | All actions pinned to commit SHAs; workflows audited by zizmor | Done |
| T | Compromised base image (moved tag) | Images pinned by digest | Done |
| T | Malicious or vulnerable Python package | `uv.lock` with hashes; pip-audit in CI; Dependabot with a 7-day cooldown | Done |
| T | Vulnerable OS packages in the images | Grype scan of the API and web images in CI, fails on fixable high/critical; both install the day's security updates at build time and CI builds those layers without cache | Done |
| T | Malicious or vulnerable JavaScript package | None used: no npm, no framework, no build step | Done |
| I | Secret committed to the repository | gitleaks as pre-commit hook and over the full git history in CI | Done |
| E | CI token abused by a compromised step | `GITHUB_TOKEN` read-only; `persist-credentials: false` on checkout | Done |

## 4. Accepted risks

| Risk | Reason | Revisit |
|---|---|---|
| Medium-severity CVEs in the Python 3.12 interpreter, fixed only in newer minor versions | 3.12 is required by the project brief and receives security fixes until 2028 | When moving to a newer Python |
| Debian and Alpine packages fixed after the pinned base images were built | Every build installs the day's security updates, and CI rebuilds those layers without cache; Dependabot also refreshes the digests. Builds are therefore not bit-for-bit reproducible | Weekly (Dependabot) |
| The access token is in JavaScript memory, where an XSS could read it | No storage, a strict CSP and `textContent` only; an HttpOnly cookie needs CSRF protection and a same-site deployment | If the frontend grows or third-party scripts are added |
| Unencrypted traffic between containers | Single host, isolated Docker network | If the database moves to another host |
| Development placeholders in `.env.example` | Rejected at startup in production | — |
| Access tokens cannot be revoked; no logout on the server | Tokens live 15 minutes and are checked against the user table on every request; a revocation list or refresh tokens add state for little gain at this size | If sessions must be ended remotely |
| No password reset | No email address is kept (data minimisation) | If accounts gain value worth recovering |
| Registration reveals whether a username is taken | No email to confirm through; rate limited | — |
| Rate limit counters are per process and reset on restart | One instance; Redis would add a service to run and secure | When running more than one instance |
| The local model is slow (about 15 s a sentence on a CPU) and was checked on 10 sentences only | Free text is an extra next to the form-based endpoint; the mock is the default | If free text becomes the main path |
| Ollama does not document that `enum` in the schema is enforced | Catalog names are checked again in code; the schema only guides the model | — |
| No `aud` claim | One service signs and verifies the tokens; an audience matters only when several services accept them | If another service starts accepting these tokens |

## 5. Out of scope

TLS termination and the reverse proxy, host OS hardening, network-level DDoS protection,
and the security of the LLM provider itself.

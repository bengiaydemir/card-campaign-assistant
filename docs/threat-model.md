# Threat model

A living document, updated at the end of every stage. Method: data-flow diagram with trust
boundaries, then STRIDE per element. Each threat has a status: **Done** (implemented and
tested), **Planned** (designed for a specific stage) or **Accepted** (residual risk, with the
reason).

*Last updated: Stage 0 (repository skeleton).*

## 1. System overview

The user describes a purchase in free text; an LLM extracts structured intent; the
recommendation engine matches it with active campaigns on the user's cards and ranks the
options. A background worker collects public campaign pages from banks and uses the LLM to
turn campaign text into structured rules.

```mermaid
flowchart LR
    browser([Browser / frontend])
    subgraph host[Docker host]
        api[API]
        worker[Worker]
        jobs["db-init, migrate<br/>(one-shot jobs)"]
        db[(PostgreSQL)]
    end
    llm[[LLM provider]]
    banks[[Bank campaign pages]]
    ci[[GitHub Actions / registries]]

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
| TB1 | Internet → API | Untrusted requests: credentials, tokens, free-text purchase descriptions |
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
| LLM API key and quota | Cost abuse, denial of service | Medium |
| Availability of the API | Core function | Medium |

## 3. Threats and controls (STRIDE)

### API (TB1)

| STRIDE | Threat | Control | Status |
|---|---|---|---|
| S | Credential stuffing / brute force on login | Rate limit per IP and account, Argon2id password hashes, generic error messages | Planned (Stage 2) |
| S | Stolen or forged JWT | Short-lived access tokens, strong signing key from the environment, `alg` pinned, `exp`/`iat`/`aud` validated | Planned (Stage 2) |
| T | Tampered input (mass assignment, type confusion) | Pydantic schemas with explicit fields for every request; ORM models never bound to input | Planned (Stage 1–2) |
| R | User denies an action; admin actions untraceable | Structured audit log for login and admin actions | Planned (Stage 2) |
| I | Stack traces or internals in error responses | Generic 500 body, details only in server logs | Done |
| I | Personal data cached by browsers or proxies | `Cache-Control: no-store` on every response | Done |
| I | Fingerprinting and API discovery | No `Server` header; Swagger/OpenAPI disabled in production | Done |
| I | Cross-origin reads from a malicious site | Explicit CORS origins (`*`/`null` rejected at startup), no credentialed CORS, HTTPS-only origins in production | Done |
| I | Clickjacking, MIME sniffing | `X-Frame-Options: DENY`, `CSP: frame-ancestors 'none'`, `nosniff`; HSTS in production | Done |
| D | LLM endpoint abused to burn quota or block the service | Per-user rate limits, input length limits, request timeouts | Planned (Stage 2) |
| E | Horizontal privilege escalation (IDOR: another user's cards) | Every query scoped to the authenticated user in the repository layer; tests for cross-user access | Planned (Stage 1–2) |
| E | Running production with development defaults | Startup fails on placeholder/short passwords or non-HTTPS origins in production | Done |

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

### LLM integration (TB3)

| STRIDE | Threat | Control | Status |
|---|---|---|---|
| T | Prompt injection in user text changes the model's task | User text passed as data in a fixed template; output only accepted if it validates against a strict Pydantic schema; the model cannot call tools or reach the database | Planned (Stage 2) |
| T | Stored prompt injection in scraped campaign text | Same schema validation; extracted rules are bounded (e.g. discount ≤ 100 %, positive amounts) and flagged for review when implausible | Planned (Stage 3) |
| I | Personal data sent to a third-party provider | Only the purchase text is sent, never identities or card lists; local model (Ollama) supported | Planned (Stage 2) |
| D | Provider slow or down | Timeouts, retries with backoff, mock provider for tests | Planned (Stage 2) |

### Campaign collection worker (TB4)

| STRIDE | Threat | Control | Status |
|---|---|---|---|
| S / I | SSRF: a scraped link points to internal services (`db`, cloud metadata) | Allowlist of bank domains; resolve and block private, loopback and link-local addresses; no redirects outside the allowlist | Planned (Stage 3) |
| T | Malicious content exploits the parser or headless browser | Run Playwright in a separate, unprivileged container; size and time limits per page | Planned (Stage 3) |
| R | Unclear origin of a campaign rule | Raw text, source URL and fetch time stored with every campaign | Planned (Stage 3) |
| D | Getting blocked, or overloading bank sites | robots.txt honoured, per-domain rate limit, 2–3 banks only | Planned (Stage 3) |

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
| T | Vulnerable OS packages in the image | Grype scan in CI, fails on fixable high/critical | Done |
| I | Secret committed to the repository | gitleaks as pre-commit hook and over the full git history in CI | Done |
| E | CI token abused by a compromised step | `GITHUB_TOKEN` read-only; `persist-credentials: false` on checkout | Done |

## 4. Accepted risks

| Risk | Reason | Revisit |
|---|---|---|
| Medium-severity CVEs in the Python 3.12 interpreter, fixed only in newer minor versions | 3.12 is required by the project brief and receives security fixes until 2028 | When moving to a newer Python |
| Debian packages with fixes not yet in the pinned base image | The digest is refreshed by Dependabot once the upstream image is rebuilt | Weekly (Dependabot) |
| Unencrypted traffic between containers | Single host, isolated Docker network | If the database moves to another host |
| Development placeholders in `.env.example` | Rejected at startup in production | — |

## 5. Out of scope

TLS termination and the reverse proxy, host OS hardening, network-level DDoS protection,
and the security of the LLM provider itself.

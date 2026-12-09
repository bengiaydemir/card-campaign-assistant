# syntax=docker/dockerfile:1
#
# Multi-stage build:
#   builder     -> installs locked production deps into /opt/venv (has uv, not shipped)
#   dev-builder -> same + dev deps (pytest, ruff, mypy)
#   dev         -> used by compose.override.yaml: hot reload, source bind-mounted
#   runtime     -> final production image: only venv + app code, non-root user (default target)

#
# Base images are pinned by digest (tag kept for readability): a tag can be re-pointed to a
# different image, a digest cannot. Dependabot proposes digest updates as pull requests.

# ---------------------------------------------------------------- base
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH"
# Debian security fixes can land before the official image is rebuilt: install them at build
# time so an already-fixed CVE never ships. Trade-off: builds are no longer bit-for-bit
# reproducible, because each build takes the day's latest patched packages.
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && rm -rf /var/lib/apt/lists/*
# Fixed UID/GID so file ownership is predictable across environments.
RUN groupadd --system --gid 1000 app \
 && useradd --system --uid 1000 --gid app --create-home --home-dir /home/app app
WORKDIR /app

# ---------------------------------------------------------------- builder
FROM base AS builder
COPY --from=ghcr.io/astral-sh/uv:0.13.13@sha256:b22461f453ec935bce4a4c3f81f6a0b108868936a28d19ba268187a561bb27af /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never
# Only the dependency manifests are copied first: this layer is cached until they change,
# so editing application code does not reinstall every package.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

FROM builder AS dev-builder
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen

# ---------------------------------------------------------------- dev
FROM base AS dev
COPY --from=dev-builder /opt/venv /opt/venv
COPY --chown=app:app . .
USER app
EXPOSE 8000
CMD ["uvicorn", "--factory", "app.main:create_app", "--host", "0.0.0.0", "--port", "8000", "--reload", "--no-server-header"]

# ---------------------------------------------------------------- runtime (production)
FROM base AS runtime
# pip is never used at runtime (uv installed everything in the builder): removing it shrinks
# the attack surface and drops its CVEs from the image.
RUN python -m pip uninstall --yes --quiet pip
COPY --from=builder /opt/venv /opt/venv
# Code stays owned by root and is only readable by the app user: even without a read-only
# root filesystem (compose.yaml), a compromised process cannot modify the application.
COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"]
CMD ["uvicorn", "--factory", "app.main:create_app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--no-server-header"]

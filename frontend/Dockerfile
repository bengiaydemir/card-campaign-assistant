# The one-page frontend: static files served by an unprivileged nginx (UID 101, port 8080).
# No build step and no npm packages: nothing to audit but these files and the base image.
FROM nginxinc/nginx-unprivileged:1.31.7-alpine-slim@sha256:a8cb0f33d51fa107c96fd2bd3a71aaf564ec131e9d2bdf8700944f0ed8b170d7

# The pinned base can lag behind Alpine's security fixes (busybox, OpenSSL): install the
# day's updates on every build. CI builds this image without cache, so a stale layer never
# brings fixed CVEs back. Then back to the unprivileged user the base runs as.
USER root
RUN apk upgrade --no-cache
USER 101

# Copied as root: the nginx user can read the files but never change them.
COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY public/ /usr/share/nginx/html/

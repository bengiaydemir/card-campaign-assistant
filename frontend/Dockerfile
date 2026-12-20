# The one-page frontend: static files served by an unprivileged nginx (UID 101, port 8080).
# No build step and no npm packages: nothing to audit but these files and the base image.
FROM nginxinc/nginx-unprivileged:1.31.7-alpine-slim@sha256:a8cb0f33d51fa107c96fd2bd3a71aaf564ec131e9d2bdf8700944f0ed8b170d7

# Copied as root: the nginx user can read the files but never change them.
COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY public/ /usr/share/nginx/html/

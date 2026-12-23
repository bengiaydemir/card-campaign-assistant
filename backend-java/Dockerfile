# syntax=docker/dockerfile:1
#
# Multi-stage build, the same rules as backend/Dockerfile:
#   build   -> the JDK and Maven (through the wrapper) build the jar; not shipped
#   runtime -> a JRE, the application layers and a non-root user (default target)
#
# Base images are pinned by digest (tag kept for readability): a tag can be re-pointed, a
# digest cannot. Dependabot proposes digest updates as pull requests.

# ---------------------------------------------------------------- build
FROM eclipse-temurin:25-jdk-alpine@sha256:22edbb1021420ae6e248519d1af07577742314d67d4c60fcbb2e285b7e47fa78 AS build
WORKDIR /src
# The wrapper and the pom first: this layer is cached until they change, so editing code
# does not download every dependency again.
COPY .mvn ./.mvn
COPY mvnw pom.xml ./
RUN --mount=type=cache,target=/root/.m2 ./mvnw --batch-mode --no-transfer-progress dependency:go-offline
COPY src ./src
# Tests need Docker for Testcontainers, which a build has not got: CI runs them in the Java
# job before this image is built.
RUN --mount=type=cache,target=/root/.m2 ./mvnw --batch-mode --no-transfer-progress package -DskipTests \
 && java -Djarmode=tools -jar target/card-campaign-java-*.jar extract --layers --launcher --destination /extracted

# ---------------------------------------------------------------- runtime (production)
FROM eclipse-temurin:25-jre-alpine@sha256:69c2a26e9894016e274c880fa542956d005b3755f84db765145185e87405bd89 AS runtime
# Alpine security fixes can land before the image is rebuilt: install them at build time.
RUN apk upgrade --no-cache
# Fixed UID/GID, as in the Python image.
RUN addgroup -S -g 1000 app && adduser -S -u 1000 -G app -h /home/app app
WORKDIR /app
# One layer per kind, least often changed first: a code change rebuilds only the last one.
# Owned by root: the app user can read the code but not change it.
COPY --from=build /extracted/dependencies/ ./
COPY --from=build /extracted/spring-boot-loader/ ./
COPY --from=build /extracted/snapshot-dependencies/ ./
COPY --from=build /extracted/application/ ./
USER app
# The JVM sizes its heap from the container's memory limit (compose.yaml), not the host's.
ENV JAVA_TOOL_OPTIONS="-XX:MaxRAMPercentage=75"
EXPOSE 8081
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=3 \
    CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8081/actuator/health"]
ENTRYPOINT ["java", "org.springframework.boot.loader.launch.JarLauncher"]

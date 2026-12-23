# CarbonKhata in one container: product API, web app, simulator + demo controls, dummy-API hub, embedded PostgreSQL,
# behind nginx on one port (7860, runs as uid 1000). Used by GitHub Codespaces (.devcontainer), any Docker host, and Hugging Face
# Docker Spaces (paid). Plain Docker:
#   docker build -t carbonkhata . && docker run -p 7860:7860 carbonkhata   →  http://localhost:7860
# All data is fictional demo data and is re-created on every fresh start. See docs/codespaces.md and docs/hosting.md.

# ---------- 1. build the two front ends
FROM node:20-slim AS web
WORKDIR /src
COPY web/package.json web/package-lock.json web/
RUN cd web && npm ci --no-audit --no-fund
COPY sim/control-panel/package.json sim/control-panel/package-lock.json sim/control-panel/
RUN cd sim/control-panel && npm ci --no-audit --no-fund
COPY web web
COPY sim/control-panel sim/control-panel
RUN cd web && npm run build && cd ../sim/control-panel && npm run build

# ---------- 2. runtime
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends nginx curl git procps && rm -rf /var/lib/apt/lists/* \
 && useradd -m -u 1000 user
WORKDIR /app
COPY api/requirements.txt api/requirements.txt
RUN pip install --no-cache-dir -r api/requirements.txt pgserver
COPY --chown=user . .
COPY --from=web --chown=user /src/web/dist web/dist
COPY --from=web --chown=user /src/sim/control-panel/dist sim/control-panel/dist
RUN rm -f .env && chown user:user /app
ENV PYTHONUNBUFFERED=1 \
    XDG_RUNTIME_DIR=/tmp/runtime-user \
    DATABASE_URL=embedded \
    CARBONKHATA_DATA_DIR=/home/user/data/pgdata \
    STORAGE_DIR=/home/user/data/captures \
    MQTT_ENABLED=false \
    OTP_DEV_ECHO=true \
    SCHEDULER_ENABLED=true \
    DEMO_RESET_ENABLED=true \
    API_URL=http://127.0.0.1:8000 \
    MOCK_HUB_URL=http://127.0.0.1:9000 \
    PORT=7860
USER user
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s CMD curl -fsS http://127.0.0.1:7860/healthz || exit 1
CMD ["bash", "deploy/start.sh"]

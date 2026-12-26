# syntax=docker/dockerfile:1

# ==============================================================================
# Stage 1: Frontend Production Build (React 19 + Vite)
# ==============================================================================
FROM node:22-alpine@sha256:83d923b3c7447fd998cbada9d918d67f64efc7375a104f4ce681f0e8cd496400 AS frontend-builder

WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY frontend/ ./
RUN npm run build

# ==============================================================================
# Stage 2: Unprivileged Nginx SPA + Same-Origin Reverse Proxy
# ==============================================================================
FROM nginx:1.27-alpine@sha256:65645c7bb6a0661892a8b03b89d0743208a18dd2f3f17a54ef4b76fb8e2f2a10 AS frontend

COPY --from=frontend-builder /build/frontend/dist /usr/share/nginx/html
COPY docker/nginx.conf /etc/nginx/conf.d/default.conf

RUN mkdir -p /var/cache/nginx /var/log/nginx /tmp/nginx \
    && chown -R nginx:nginx /usr/share/nginx/html /var/cache/nginx /var/log/nginx /tmp/nginx /etc/nginx/conf.d \
    && sed -i 's|pid[[:space:]]\+/[^;]*;|pid /tmp/nginx/nginx.pid;|g' /etc/nginx/nginx.conf \
    && sed -i '/^user /d' /etc/nginx/nginx.conf

USER nginx
EXPOSE 8080

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD wget -q -O /dev/null http://127.0.0.1:8080/nginx-health || exit 1

# ==============================================================================
# Stage 3: FastAPI Backend + Alembic + ReportLab Linux Fonts (Python 3.13)
# ==============================================================================
FROM python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f AS backend

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    UVICORN_WORKERS=1

WORKDIR /app

# Install DejaVu fonts for crisp INR rupee symbol (U+20B9) rendering in ReportLab PDFs
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.lock /app/backend/requirements.lock
RUN pip install --no-cache-dir --require-hashes -r /app/backend/requirements.lock \
    && pip check

COPY backend /app/backend
COPY docker/migrate_and_verify.py /app/docker/migrate_and_verify.py

RUN groupadd --gid 10001 appgroup \
    && useradd --uid 10001 --gid appgroup --shell /usr/sbin/nologin --create-home appuser \
    && chown -R appuser:appgroup /app

USER appuser
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; r = urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4); assert r.status == 200" || exit 1

# Single ASGI worker (--workers 1, no --reload) matches process-local locks/scheduler design
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]

# ==============================================================================
# Stage 4: Isolated Linux Test Runner (Never included in runtime/migrate stages)
# ==============================================================================
FROM backend AS backend-test

USER root
COPY backend/requirements-test.lock /app/backend/requirements-test.lock
RUN pip install --no-cache-dir --require-hashes -r /app/backend/requirements-test.lock \
    && pip check

USER appuser

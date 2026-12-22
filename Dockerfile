# Multi-stage production Dockerfile for Dakini AI Geographical Scraping & SaaS Platform

# Stage 1: Build React 19 CDE Workbench frontend
FROM node:20-alpine AS frontend-builder
WORKDIR /frontend
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# Stage 2: Production Python runtime
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8000 \
    WEB_CONCURRENCY=2 \
    LOG_FORMAT=json

WORKDIR /app

# Create non-root runtime user
RUN groupadd --gid 10001 appgroup \
    && useradd --uid 10001 --gid appgroup --shell /usr/sbin/nologin --create-home appuser

# Install Python dependencies first for layer caching
COPY requirements.txt ./
RUN pip install --upgrade pip \
    && pip install -r requirements.txt

# Copy application source, docs, and built frontend assets
COPY app/ ./app/
COPY docs/ ./docs/
COPY architecture_diagram.svg ./architecture_diagram.svg
COPY supabase_schema.sql ./supabase_schema.sql
COPY run.py export_db_to_excel.py ./
COPY --from=frontend-builder /frontend/dist ./frontend/dist

# Ensure writable data/log/export/invoice directories owned by non-root user
RUN mkdir -p /app/data/logs /app/data/exports /app/data/cde_runs /app/data/invoices \
    && chown -R appuser:appgroup /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os, urllib.request; port = os.getenv('PORT', '8000'); urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=4)" || exit 1

CMD ["sh", "-c", "exec gunicorn app.main:app -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:${PORT:-8000} --workers ${WEB_CONCURRENCY:-2} --timeout 120 --graceful-timeout 30 --access-logfile - --error-logfile -"]

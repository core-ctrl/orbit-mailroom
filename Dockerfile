# ==============================================================================
# Orbit Mailroom - Production Multi-Stage Dockerfile
# ==============================================================================
# Multi-arch support (linux/amd64, linux/arm64)
# Multi-stage build with non-root user (UID 10001) for strict runtime security.
# ==============================================================================

# ------------------------------------------------------------------------------
# Stage 1: Build & Dependencies
# ------------------------------------------------------------------------------
FROM python:3.11-slim AS builder

WORKDIR /build

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Install build tools required for native extensions
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libxml2-dev \
    libxslt1-dev \
    && rm -rf /var/lib/apt/lists/*

# Install python dependencies to user directory
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir --user -r requirements.txt

# ------------------------------------------------------------------------------
# Stage 2: Minimal Production Runtime
# ------------------------------------------------------------------------------
FROM python:3.11-slim AS runner

LABEL org.opencontainers.image.title="Orbit Mailroom" \
      org.opencontainers.image.description="Self-hosted AI email support triage & response desk" \
      org.opencontainers.image.source="https://github.com/core-ctrl/orbit-mailroom" \
      org.opencontainers.image.licenses="MIT"

# Security: Create unprivileged non-root service user
RUN groupadd -g 10001 mailroom && \
    useradd -u 10001 -g mailroom -s /bin/bash -m mailroom

WORKDIR /app

# Prevent Python bytecode and buffer stdout/stderr
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/home/mailroom/.local/bin:$PATH

# Copy pre-compiled dependencies from builder
COPY --from=builder --chown=mailroom:mailroom /root/.local /home/mailroom/.local

# Copy application code with unprivileged ownership
COPY --chown=mailroom:mailroom src/ ./src/
COPY --chown=mailroom:mailroom config/ ./config/
COPY --chown=mailroom:mailroom scripts/ ./scripts/

# Pre-create all volume mount targets with unprivileged ownership (UID 10001)
RUN mkdir -p /app/data /app/data/chroma_db /app/logs /app/config && \
    chown -R mailroom:mailroom /app

# Switch to unprivileged user
USER mailroom

# Default dashboard port
EXPOSE 8080

# Production container health check via /healthz
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://localhost:8080/healthz', timeout=4).getcode() == 200 else 1)" || exit 1

# Default command: runs the web review dashboard & webhook server
CMD ["python", "src/web/server.py"]

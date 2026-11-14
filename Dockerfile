# ==============================================================================
# AI Support Email Analysis System - Dockerfile
# ==============================================================================
# Multi-stage build for a lean production image.
# ==============================================================================

FROM python:3.11-slim AS base

# Prevent Python from writing .pyc files and enable unbuffered output
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Set working directory
WORKDIR /app

# Install system dependencies required by lxml and other native packages
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        build-essential \
        libxml2-dev \
        libxslt1-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy and install Python dependencies first (layer caching)
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy application source code and configuration
COPY src/ ./src/
COPY config/ ./config/

# Create runtime directories
RUN mkdir -p data/chroma_db logs reports

# Expose no ports (this is a worker, not a web service)
# Health checks are done via process status

# Default command
CMD ["python", "src/main.py"]

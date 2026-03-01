FROM python:3.11-slim

WORKDIR /app

# Install system deps
RUN apt-get update && apt-get install -y \
    git \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for caching
COPY pyproject.toml ./
RUN pip install --no-cache-dir -e .

# Copy source
COPY mark2/ ./mark2/

# Create data directory (Railway volume)
RUN mkdir -p /data

# Environment
ENV PYTHONUNBUFFERED=1
ENV M2_DIR=/data

# Health check
HEALTHCHECK --interval=30s --timeout=30s --start-period=5s --retries=3 \
    CMD python -c "print('healthy')" || exit 1

CMD ["python", "-m", "mark2.cli", "run"]

FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY pyproject.toml requirements.txt ./
RUN pip install --no-cache-dir -e .

# Copy source
COPY mark2/ ./mark2/
COPY tests/ ./tests/

# Create data directory
RUN mkdir -p /data

# Environment
ENV PYTHONUNBUFFERED=1
ENV M2_DIR=/data

# Run bot
CMD ["python", "-m", "mark2.cli", "run"]

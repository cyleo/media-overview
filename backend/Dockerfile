FROM python:3.12-slim

WORKDIR /app

# Install uv for fast dependency management (pinned: upgrade deliberately)
COPY --from=ghcr.io/astral-sh/uv:0.11.8 /uv /uvx /bin/

# Install system dependencies if needed
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy dependency specifications
COPY pyproject.toml uv.lock ./

# Install project dependencies (runtime only; tests run with `uv run --with pytest pytest`)
RUN uv sync --no-cache --frozen

# Copy application source
COPY . .

# Ensure uploads directory exists
RUN mkdir -p /app/uploads

EXPOSE 8000

ENV PYTHONUNBUFFERED=1

CMD ["uv", "run", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]

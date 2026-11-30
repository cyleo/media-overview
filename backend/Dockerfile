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

# Run as an unprivileged user. Docker gives new named volumes the owner of these directories; a bind mount
# must be writable for uid 1000 (`chown -R 1000:1000 <dir>`).
RUN useradd --system --uid 1000 --no-create-home app \
    && mkdir -p /app/uploads /app/data \
    && chown app:app /app/uploads /app/data
USER app

EXPOSE 8000

ENV PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:$PATH"

# uvicorn straight from the venv: `uv run` would try to sync (write) the venv as this user.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]

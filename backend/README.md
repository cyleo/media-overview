# Media Overview — Backend

FastAPI backend service for physical media tracking, metadata management, and AI vision ingestion.

## Requirements

- Python >= 3.12
- [uv](https://docs.astral.sh/uv/) package manager

## Development Setup

```bash
# Install dependencies
uv sync

# Run development server
uv run uvicorn main:app --reload --port 8000
```

The interactive API documentation is accessible at `http://localhost:8000/docs`.

## Environment Variables

- `DATABASE_URL`: SQLite or PostgreSQL database connection string (default: `sqlite:///database.db`).
- `GEMINI_API_KEY`: Fallback Google Gemini API key.
- `OPENROUTER_API_KEY`: Fallback OpenRouter API key.
- `LITELLM_API_KEY`, `TMDB_API_KEY`, `IGDB_CLIENT_ID`, `IGDB_CLIENT_SECRET`: Fallbacks for keys not set in Settings.

The AI provider is chosen in Settings (default: Gemini).

API keys and provider preferences configured in the web UI will override these defaults and persist in the SQLite database.

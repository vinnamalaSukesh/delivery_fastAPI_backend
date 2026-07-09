FROM python:3.13-slim

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

# Copy dependency files first so this layer is cached unless deps change
COPY pyproject.toml uv.lock ./

# Install dependencies (no dev dependencies needed for production services)
RUN uv sync --frozen --no-dev

# Copy the rest of the application source
COPY . .

# Use the virtualenv created by uv
ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 8000

CMD uvicorn core.main:app --host 0.0.0.0 --port ${PORT:-8000}
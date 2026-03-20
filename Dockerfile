FROM python:3.12-slim

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

# Copy dependency files
COPY pyproject.toml uv.lock ./

# Install dependencies (no dev dependencies needed for production services)
RUN uv sync --frozen --no-dev

# Use the virtualenv created by uv
ENV PATH="/app/.venv/bin:$PATH"
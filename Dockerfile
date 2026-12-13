# Build stage
FROM python:3.12-slim AS builder

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app

# Install uv
RUN pip install --no-cache-dir uv

# Copy dependency files first to improve build caching
COPY pyproject.toml uv.lock ./

# Install production dependencies without installing the project itself
RUN uv sync --frozen --no-dev


# Runtime stage
FROM python:3.12-slim AS runtime

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app

WORKDIR /app

# Create a non-root user
RUN groupadd --system app && \
    useradd --system --gid app --create-home app

# Copy virtual environment from builder
COPY --from=builder /opt/venv /opt/venv

# Copy application source code and configuration
COPY --chown=app:app app/ ./app/
COPY --chown=app:app migrations/ ./migrations/
COPY --chown=app:app scripts/ ./scripts/
COPY --chown=app:app alembic.ini ./

# Run as non-root user
USER app

EXPOSE 8000

CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]

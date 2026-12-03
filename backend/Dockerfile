FROM python:3.12-slim

# Instalar uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# Dependencias de sistema para psycopg (PostgreSQL)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libpq-dev curl \
    && rm -rf /var/lib/apt/lists/*

# Copiar manifests primero para cachear dependencias
COPY pyproject.toml uv.lock* ./

# Si hay lockfile usa frozen, si no genera uno nuevo
RUN if [ -f uv.lock ]; then \
      uv sync --frozen; \
    else \
      uv sync; \
    fi

COPY . .

EXPOSE 8000

CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

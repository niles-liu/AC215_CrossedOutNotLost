FROM node:22-slim AS frontend

RUN corepack enable && corepack prepare pnpm@10.11.0 --activate

WORKDIR /frontend

COPY src/frontend/package.json src/frontend/pnpm-lock.yaml ./

RUN pnpm install --frozen-lockfile

COPY src/frontend/ .

RUN pnpm build


FROM python:3.14-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

COPY pyproject.toml uv.lock ./

RUN uv sync --frozen --no-dev --group deploy --no-install-project

COPY . .

RUN uv sync --frozen --no-dev --group deploy

COPY --from=frontend /frontend/dist /app/src/backend/static


FROM python:3.14-slim

RUN groupadd --gid 1000 app && \
    useradd --uid 1000 --gid app --shell /bin/bash --create-home app

WORKDIR /app

COPY --from=builder --chown=app:app /app /app

USER app

ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"]

CMD ["gunicorn", "src.backend.app:app", "--bind", "0.0.0.0:8000", "--workers", "1", "--worker-class", "uvicorn.workers.UvicornWorker"]

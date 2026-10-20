FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

COPY src/pipeline/ingest/pyproject.toml src/pipeline/ingest/uv.lock pipeline/ingest/
RUN cd pipeline/ingest && uv sync --locked --no-install-project

COPY src/pipeline/__init__.py pipeline/
COPY src/pipeline/common.py pipeline/
COPY src/pipeline/ingest/ pipeline/ingest/

ENV PATH="/app/pipeline/ingest/.venv/bin:$PATH"

CMD ["python", "-m", "pipeline.ingest", "--out", "/data/ingest"]

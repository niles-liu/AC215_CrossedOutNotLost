FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

COPY src/pipeline/preprocess/pyproject.toml src/pipeline/preprocess/uv.lock pipeline/preprocess/
RUN cd pipeline/preprocess && uv sync --locked --no-install-project

COPY src/pipeline/__init__.py pipeline/
COPY src/pipeline/common.py pipeline/
COPY src/pipeline/preprocess/ pipeline/preprocess/

ENV PATH="/app/pipeline/preprocess/.venv/bin:$PATH"

CMD ["python", "-m", "pipeline.preprocess", "--in", "/data/ingest", "--out", "/data/preprocess"]

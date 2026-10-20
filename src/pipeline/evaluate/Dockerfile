FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

COPY src/pipeline/evaluate/pyproject.toml src/pipeline/evaluate/uv.lock pipeline/evaluate/
RUN cd pipeline/evaluate && uv sync --locked --no-install-project

COPY src/pipeline/__init__.py pipeline/
COPY src/pipeline/common.py pipeline/
COPY src/pipeline/evaluate/ pipeline/evaluate/

ENV PATH="/app/pipeline/evaluate/.venv/bin:$PATH"

CMD ["python", "-m", "pipeline.evaluate", "--in", "/data/baseline", "--out", "/data/evaluate"]

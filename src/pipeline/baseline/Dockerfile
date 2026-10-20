FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

COPY src/pipeline/baseline/pyproject.toml src/pipeline/baseline/uv.lock pipeline/baseline/
RUN cd pipeline/baseline && uv sync --locked --no-install-project

COPY src/pipeline/__init__.py pipeline/
COPY src/pipeline/common.py pipeline/
COPY src/pipeline/baseline/ pipeline/baseline/

ENV PATH="/app/pipeline/baseline/.venv/bin:$PATH"

CMD ["python", "-m", "pipeline.baseline", "--in", "/data/preprocess", "--out", "/data/baseline"]

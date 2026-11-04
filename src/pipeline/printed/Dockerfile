FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

COPY src/pipeline/printed/pyproject.toml src/pipeline/printed/uv.lock pipeline/printed/
RUN cd pipeline/printed && uv sync --locked --no-install-project

COPY src/pipeline/__init__.py pipeline/
COPY src/pipeline/common.py pipeline/
COPY src/pipeline/printed/ pipeline/printed/

ENV PATH="/app/pipeline/printed/.venv/bin:$PATH"

CMD ["python", "-m", "pipeline.printed", "--out", "/data/printed"]

FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

COPY src/pipeline/hwg/pyproject.toml src/pipeline/hwg/uv.lock pipeline/hwg/
RUN cd pipeline/hwg && uv sync --locked --no-install-project

COPY src/pipeline/__init__.py pipeline/
COPY src/pipeline/common.py pipeline/
COPY src/pipeline/hwg/ pipeline/hwg/

ENV PATH="/app/pipeline/hwg/.venv/bin:$PATH"

CMD ["python", "-m", "pipeline.hwg", "--out", "/data/hwg"]

FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

COPY src/pipeline/train/pyproject.toml src/pipeline/train/uv.lock pipeline/train/
RUN cd pipeline/train && uv sync --locked --no-install-project --no-dev

COPY src/pipeline/__init__.py pipeline/
COPY src/pipeline/common.py src/pipeline/tracking.py pipeline/
COPY src/pipeline/hwg/split.json pipeline/hwg/
COPY src/pipeline/train/ pipeline/train/

ENV PATH="/app/pipeline/train/.venv/bin:$PATH"

CMD ["python", "-m", "pipeline.train", "--in", "/data/hwg", "--printed", "/data/printed", \
     "--print-train", "/data/printtrain", "--out", "/data/train"]

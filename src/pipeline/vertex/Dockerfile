# A stage image plus what its Vertex step needs: google-cloud-storage for the step wrapper, in the
# image's system python so the stage's own venv stays as its lockfile pinned it.
#   docker build -f src/pipeline/vertex/Dockerfile --build-arg BASE=<stage image> .
ARG BASE
FROM ${BASE}

RUN uv pip install --python /usr/local/bin/python3 --system --break-system-packages \
    "google-cloud-storage==3.17.1"

COPY src/pipeline/vertex/step.py /app/vertex_step.py

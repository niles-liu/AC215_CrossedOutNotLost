# Crossed Out, Not Lost: Deletion-Aware Transcription for Historical Climate Data Rescue

AC215 (Fall 2026) project by Niles Liu, Wilson Zhu and Vivian Liu.

The project finds struck-through entries in historical ship logbooks (NARA scans transcribed by
Old Weather), starting with the dry-bulb air temperature column. It links each struck value to its
correction and sends low-confidence decisions to human review instead of committing them. Cell
values come from the existing Old Weather transcriptions; transcribing them ourselves is out of
scope. Strike detection builds on
[`pdf-strikethrough-detect`](https://pypi.org/project/pdf-strikethrough-detect/), an open-source
package by Niles Liu, installed from PyPI.

## Setup

Needs [uv](https://docs.astral.sh/uv/). The project runs on Python 3.14, which `uv sync` downloads
if it is missing.

```bash
git clone https://github.com/niles-liu/ac215-climate-data-rescue.git
cd ac215-climate-data-rescue
uv sync                         # core + dev dependencies
uv run ruff check .             # lint
uv run ruff format --check .    # format
uv run pytest                   # tests
```

`uv sync --all-groups` also installs the `deploy` and `frontier` groups. Add a dependency with
`uv add <pkg>`, or `uv add --group dev <pkg>` for a dev-only one.

## Secrets

Copy `.env.example` to `.env` and fill it in; `.env` is git-ignored. Credential files, such as a
GCP service-account JSON, go in a `secrets/` folder beside the repo, never inside it. In
Kubernetes, secrets go in the `climate-data-rescue-secrets` Secret and other settings in
`k8s/configmap.yaml`.

## Project Structure

```
ac215-climate-data-rescue/
  benchmarks/frontier/    # Frontier-model benchmark plan
  k8s/                    # Kubernetes manifests (AWS EKS draft, moving to GKE)
  milestone-guidelines/   # AC215 course milestone requirements
  tests/                  # Test suite
  ROADMAP.md              # Plan for MS2 to MS5
```

## API

The backend exposes a REST API for strikethrough detection. Interactive docs are available at
`/docs` when the server is running. See [API.md](API.md) for endpoint details, schemas, and
curl examples.

## Monitoring

Structured JSON logs are shipped to Cloud Logging automatically on GKE. Two log-based metrics
(error rate, request latency) and a Cloud Monitoring dashboard are configured. See
[MONITORING.md](MONITORING.md) for log access, sample queries, and dashboard setup.

## Frontier Benchmark

The benchmark has its own pinned environment, separate from the project's:

```bash
uv venv benchmarks/frontier/.venv --python 3.14
uv pip sync --python benchmarks/frontier/.venv benchmarks/frontier/requirements.txt
```

[`PLAN.md`](benchmarks/frontier/PLAN.md) gives the design and
[`PREREG.md`](benchmarks/frontier/PREREG.md) the pre-registered rules. API keys come from `.env`.

## Deployment

The image is a multi-stage build with production dependencies only. It serves `app:app` with
gunicorn on port 8000 and checks `/health`; both arrive with the API service.

```bash
docker build -t climate-data-rescue .
docker run -p 8000:8000 climate-data-rescue
```

The target is GKE ([ROADMAP.md](ROADMAP.md)); `k8s/` is still an AWS EKS draft, deployed with
kubectl and the AWS CLI. It is a Kustomize base: the deployment with resource limits and health
probes, a ClusterIP service, an ALB ingress and the configmap.

```bash
aws eks update-kubeconfig --name <cluster-name> --region <region>
kubectl apply -k k8s/
kubectl get pods -l app=climate-data-rescue
```

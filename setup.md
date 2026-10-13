# Setup Guide

## Prerequisites

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) (install: `curl -LsSf https://astral.sh/uv/install.sh | sh`)
- Docker (for containerized deployment)
- kubectl + AWS CLI (for Kubernetes deployment)

## Local Development

### 1. Clone the repo

```bash
git clone https://github.com/niles-liu/ac215-climate-data-rescue.git
cd ac215-climate-data-rescue
```

### 2. Install dependencies

```bash
# Install all dependency groups (dev + frontier)
uv sync

# Or install only dev dependencies
uv sync --group dev
```

This creates a `.venv/` virtual environment and installs all dependencies from the lockfile.

### 3. Verify the setup

```bash
uv run ruff check .        # lint
uv run ruff format --check . # format check
uv run pytest               # tests
```

## Managing Dependencies

```bash
# Add a core runtime dependency
uv add numpy

# Add a dev-only dependency
uv add --group dev pytest-cov

# Add a deploy-only dependency
uv add --group deploy fastapi

# Update the lockfile after manual pyproject.toml edits
uv lock

# Upgrade all dependencies
uv lock --upgrade
```

## Frontier Benchmarks

The frontier model comparison experiments live in `benchmarks/frontier/`. To run them:

```bash
# Install with frontier SDKs
uv sync --group frontier

# Set API keys
export ANTHROPIC_API_KEY=...
export OPENAI_API_KEY=...
export GEMINI_API_KEY=...
```

See `benchmarks/frontier/PLAN.md` for the full experimental design and `PREREG.md` for the pre-registration protocol.

## Deployment

### Docker

```bash
# Build the production image
docker build -t climate-data-rescue .

# Run locally
docker run -p 8000:8000 climate-data-rescue
```

The Dockerfile uses a multi-stage build that installs only production dependencies (no dev tools).

### Kubernetes (AWS EKS)

```bash
# Authenticate with AWS
aws eks update-kubeconfig --name <cluster-name> --region <region>

# Deploy
kubectl apply -k k8s/

# Verify
kubectl get pods -l app=climate-data-rescue
kubectl get svc climate-data-rescue
```

The K8s manifests in `k8s/` include:
- **deployment.yaml** — Pod spec with resource limits and health probes
- **service.yaml** — ClusterIP service
- **ingress.yaml** — AWS ALB ingress controller annotations
- **configmap.yaml** — Non-secret configuration
- **kustomization.yaml** — Kustomize base for environment overlays

### Environment Variables

Create a `.env` file (gitignored) for local development:

```bash
cp .env.example .env
# Edit .env with your values
```

For Kubernetes, sensitive values go in Secrets (not checked into git), non-sensitive values in the ConfigMap.

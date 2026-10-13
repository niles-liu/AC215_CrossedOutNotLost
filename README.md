# AC215 Climate Data Rescue

Climate data rescue: digitizing and extracting data from historical climate records using frontier vision-language models.

## Quick Start

See [setup.md](setup.md) for full installation and development instructions.

```bash
uv sync
uv run pytest
```

## Project Structure

```
ac215-climate-data-rescue/
  benchmarks/frontier/    # Frontier model comparison experiments
  k8s/                    # Kubernetes deployment manifests (AWS EKS)
  milestone-guidelines/   # AC215 course milestone requirements
  tests/                  # Test suite
```

## Deployment

The project is containerized for deployment on AWS EKS. See [setup.md](setup.md#deployment) for details.

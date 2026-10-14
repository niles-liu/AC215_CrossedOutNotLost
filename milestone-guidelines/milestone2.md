# Milestone 2: MLOps Infrastructure

- **Due:** Tue 10/20, 10:00 PM ET
- **Points:** 14 of 82
- **Submit:** all deliverables on a `milestone2` branch; full commit hash on Canvas
- **Graded by:** TF presentation ([format](README.md#grading-format))
- **Source:** https://harvard-iacs.github.io/2026-AC215/milestone2/

**Projects-page summary:** Move from proposal to implementation: set up reproducible environments (VM/virtual env + containers), build a containerized data pipeline with basic data management/versioning, and deliver an initial working app skeleton that reflects your MS1 mockup and user flow.

## Objectives

### Virtual Environment Setup

- Create virtual machines/environments to support containers.
- Provide clear setup documentation.

### End-to-End Containerized Pipeline

- Containerize each component (e.g., ingestion, preprocessing, RAG steps).
- Compose them into a single pipeline that runs start-to-finish.
- The pipeline must be runnable with one command (e.g., `docker compose up` or `make run`).
- Include basic data/version tracking (e.g., dataset snapshot IDs, file versions, or a lightweight versioning tool such as DVC; at minimum, document which data version each container uses).

### Teams Using Vision or Other Modalities

- Create a robust data ingestion and preprocessing pipeline.
- Train or adapt a baseline model for your task.
- Document early experiments and rationale for next technical decisions.

### Application Mock-up

- Submit a simple working app skeleton or clickable mock-up (can be minimal; basic UI with placeholder functionality is acceptable).
- Refine or extend the Milestone 1 design based on feedback and what you learned during implementation.

## Deliverables

### Virtual Environment Setup

- Screenshot of running instances (cloud or local).

### End-to-End Containerized Pipeline

- Dockerfiles + build instructions.
- `pyproject.toml` (using `uv`) for each container.
- Scripts or `docker-compose.yml` (when applicable).
- Documentation explaining the pipeline and exact run instructions.
- Evidence it works end-to-end (logs + a small sample input → output artifact).

### Teams Using Vision or Other Modalities

- Containerized pipeline for data ingestion and preprocessing.
- Baseline model training/adaptation scripts with documentation of datasets, key hyperparameters, and model versions.
- Experiment logs showing early results and planned next iteration.

### Application Mock-up

- Application mock-up/wireframe plus a minimal working app skeleton showing basic UI and back-end interaction.

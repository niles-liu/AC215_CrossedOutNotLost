# Milestone 3: Integration and Deployment

- **Due:** Thu 11/12, 10:00 PM ET
- **Points:** 18 of 82
- **Submit:** all deliverables on a `milestone3` branch; full commit hash on Canvas
- **Graded by:** TF presentation ([format](README.md#grading-format))
- **Source:** https://harvard-iacs.github.io/2026-AC215/milestone3/

**Projects-page summary:** Integrate your model into a running backend system. Teams should have advanced training workflows (experiment tracking, serverless training on Vertex AI), ML workflows with Vertex AI Pipelines, a serverless deployment (Cloud Functions or Cloud Run), production monitoring, and a working API.

## Objectives

### Advanced Training Workflows

- Experiment tracking using Weights & Biases (W&B) or an equivalent tool.
- Serverless training on Vertex AI (or documented equivalent), with at least one training run logged and reproducible (one successful run is sufficient; multiple experiments are encouraged but not required).
- If applicable: multi-GPU training or distributed training setup.

### Serverless Deployment

- Deploy your model or API using Cloud Functions or Cloud Run.
- The service should be publicly accessible or accessible to the teaching staff (if you have concerns about public access, discuss authentication options with your TF).
- Document the deployment configuration and how to redeploy.

### ML Workflows with Vertex AI

- At least one automated ML pipeline or workflow using Vertex AI Pipelines or equivalent.
- Workflow should cover data preprocessing, model training, and/or evaluation steps.

### Production Monitoring

- Basic monitoring in place: logging, error tracking, and/or performance metrics (at minimum, implement logging with Cloud Logging or equivalent and document how to access logs).
- Document what is being monitored and how to access logs or dashboards.

### Working API

- A functional API that exposes your model's predictions.
- API should be documented (endpoints, input/output format, example requests).
- API should be tested (unit tests or integration tests).

## Deliverables

### Code Submission

- All code for the components above, well-organized and documented.
- Any additions or modifications relative to Milestone 2 must be highlighted in the README.md file.

### README.md

- How to reproduce training runs (experiment tracking setup, Vertex AI job configuration).
- How to deploy the service (Cloud Functions/Cloud Run config and commands).
- How to run the ML pipeline.
- How to access the API (endpoints and example calls).

### Evidence of a Running System

Include screenshots (in the README or a dedicated folder under `docs/`) showing:

- A training run tracked in W&B (or equivalent).
- The deployed service responding to a request (e.g., a `curl` call screenshot showing the response).

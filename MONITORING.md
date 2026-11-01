# Monitoring

## Overview

The application emits structured JSON logs to stdout. On GKE, the built-in logging agent
(fluentbit) ships these to **Cloud Logging** automatically — no sidecar or agent configuration is
needed. Cloud Monitoring collects GKE system metrics (CPU, memory, pod restarts) by default.

Two custom log-based metrics are defined in the project:

| Metric | Description |
|--------|-------------|
| `api-error-rate` | Count of ERROR-severity log entries (server faults) |
| `api-latency` | Request duration extracted from `jsonPayload.duration_ms` |

A Cloud Monitoring dashboard named **Climate Data Rescue — API** visualises these alongside pod
resource usage. The dashboard definition lives in `monitoring/dashboard.json`.

## Log structure

Every HTTP request (except `/health`) produces a JSON log line:

```json
{
  "severity": "INFO",
  "message": "GET /api/batches 200",
  "timestamp": "2026-10-18T14:32:01.123456+00:00",
  "logger": "src.backend.app",
  "module": "app",
  "funcName": "log_requests",
  "lineno": 118,
  "request_id": "a1b2c3d4",
  "method": "GET",
  "path": "/api/batches",
  "status_code": 200,
  "duration_ms": 42.3
}
```

Application events add context-specific fields:

| Event | Extra fields |
|-------|-------------|
| Upload started | `batch_id`, `file_count` |
| Upload complete | `batch_id`, `pages` |
| Decision recorded | `batch_id`, `item_id`, `verdict` |
| Detection complete | `file_name`, `pages`, `word_count`, `struck`, `warnings` |
| Detection queue full | `file_name`, `severity: WARNING` |
| Detection timed out | `file_name`, `bytes`, `severity: WARNING` |
| Detection failed, in its process | `severity: ERROR`, exception traceback |
| Detection process died | `exit_code`, `severity: ERROR` |
| A MuPDF message, such as about a damaged PDF, from the detection process | `logger: pymupdf`, `severity: DEBUG` (shown with `LOG_LEVEL=debug`) |
| GCS upload failure | `severity: ERROR`, exception traceback |
| Application started | `app_env`, `log_level` |

## Accessing logs

### GCP Console

1. Navigate to **Logging → Logs Explorer**
   (`https://console.cloud.google.com/logs/query?project=ac215-group8`).
2. Set the resource filter: **Kubernetes Container** → cluster `climate-data-rescue` →
   namespace `default` → container `climate-data-rescue`.
3. Or paste this query directly:

```
resource.type="k8s_container"
resource.labels.cluster_name="climate-data-rescue"
resource.labels.namespace_name="default"
```

### gcloud CLI

```bash
gcloud logging read \
  'resource.type="k8s_container" resource.labels.cluster_name="climate-data-rescue"' \
  --project=ac215-group8 \
  --limit=50 \
  --format=json
```

## Sample queries

**All errors:**
```
resource.type="k8s_container"
resource.labels.cluster_name="climate-data-rescue"
severity>=ERROR
```

**Slow requests (>1 s), detection aside:**
```
resource.type="k8s_container"
resource.labels.cluster_name="climate-data-rescue"
jsonPayload.duration_ms>1000
jsonPayload.path!="/api/detect"
```

**Upload failures:**
```
resource.type="k8s_container"
resource.labels.cluster_name="climate-data-rescue"
jsonPayload.message=~"^Upload of .* failed$"
```

**Requests for a specific endpoint:**
```
resource.type="k8s_container"
resource.labels.cluster_name="climate-data-rescue"
jsonPayload.path="/api/detect"
```

**Trace a single request by ID:**
```
resource.type="k8s_container"
resource.labels.cluster_name="climate-data-rescue"
jsonPayload.request_id="a1b2c3d4"
```

## Monitoring dashboard

The Cloud Monitoring dashboard **Climate Data Rescue — API** contains four tiles:

1. **API Error Rate** — errors per minute from the `api-error-rate` log-based metric.
2. **API Request Latency** — p50 and p95 latency from the `api-latency` log-based metric.
3. **Pod CPU Usage** — CPU core usage from GKE system metrics.
4. **Pod Memory Usage** — memory bytes from GKE system metrics.

Access it at: **Monitoring → Dashboards → Climate Data Rescue — API**
(`https://console.cloud.google.com/monitoring/dashboards?project=ac215-group8`).

To recreate the dashboard from the definition:

```bash
gcloud monitoring dashboards create \
  --project=ac215-group8 \
  --config-from-file=monitoring/dashboard.json
```

## Local development

Structured JSON logs go to stdout in local dev too. Set `LOG_LEVEL=debug` for verbose output:

```bash
LOG_LEVEL=debug uv run uvicorn src.backend.app:app --reload
```

Every response includes an `X-Request-ID` header that matches the `request_id` in logs, making it
easy to correlate a browser request with its server-side log entry.

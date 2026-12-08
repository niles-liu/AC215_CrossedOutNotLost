# Monitoring

## Overview

The application emits structured JSON logs to stdout. The GKE cluster ships its pods' lines to
**Cloud Logging** the same way, under `resource.type="k8s_container"` with
`resource.labels.container_name="climate-data-rescue"` and the pod's name in
`resource.labels.pod_name`; the queries below work there with that filter in place of the Cloud
Run one. On Cloud Run, the platform ships every
line to **Cloud Logging** by itself, with no agent or sidecar, and parses the JSON into
`jsonPayload`, honouring its `severity`. Cloud Run also records a request log and its own metrics
(request count and latency, instance count, CPU and memory utilization) in **Cloud Monitoring**
by default.

Two custom log-based metrics are defined in the project:

| Metric | Description |
|--------|-------------|
| `api-error-rate` | Count of ERROR-severity log entries (server faults) |
| `api-latency` | Request duration extracted from `jsonPayload.duration_ms` |

A Cloud Monitoring dashboard named **Climate Data Rescue — API** visualises these alongside the
container's CPU and memory utilization. The dashboard definition lives in
`monitoring/dashboard.json`.

## Log structure

Every HTTP request (except `/health`) produces a JSON log line:

```json
{
  "severity": "INFO",
  "message": "POST /api/detect 200",
  "timestamp": "2026-10-18T14:32:01.123456+00:00",
  "logger": "src.backend.app",
  "module": "app",
  "funcName": "log_requests",
  "lineno": 118,
  "request_id": "a1b2c3d4",
  "method": "POST",
  "path": "/api/detect",
  "status_code": 200,
  "duration_ms": 42.3
}
```

Application events add context-specific fields:

| Event | Extra fields |
|-------|-------------|
| Upload started | `batch_id`, `file_count` |
| Upload complete | `batch_id`, `pages` |
| Detection complete | `file_name`, `pages`, `word_count`, `struck`, `warnings` |
| Detection queue full | `file_name`, `severity: WARNING` |
| Detection timed out | `file_name`, `bytes`, `severity: WARNING` |
| Detection failed, in its process | `severity: ERROR`, exception traceback |
| Detection process died | `exit_code`, `severity: ERROR` |
| A MuPDF message, such as about a damaged PDF, from the detection process | `logger: pymupdf`, `severity: DEBUG` (shown with `LOG_LEVEL=debug`) |
| GCS upload failure | `severity: ERROR`, exception traceback |
| Application started | `app_env`, `log_level`, `api_key_required` |

Cloud Run adds its own request log line per request (`logName` ending in `requests`, with
`httpRequest.status`, `httpRequest.latency` and the client IP), which is where a request refused
by the platform itself, such as a body over 32 MiB, shows up.

## Accessing logs

### GCP Console

1. Open the service in **Cloud Run** → `climate-data-rescue` → **Logs**
   (`https://console.cloud.google.com/run/detail/us-central1/climate-data-rescue/logs?project=ac215-group8`).
2. Or, in **Logging → Logs Explorer**
   (`https://console.cloud.google.com/logs/query?project=ac215-group8`), set the resource filter
   to **Cloud Run Revision** → service `climate-data-rescue`, or paste this query:

```
resource.type="cloud_run_revision"
resource.labels.service_name="climate-data-rescue"
```

### gcloud CLI

```bash
gcloud logging read \
  'resource.type="cloud_run_revision" resource.labels.service_name="climate-data-rescue"' \
  --project=ac215-group8 \
  --limit=50 \
  --format=json
```

`gcloud run services logs read climate-data-rescue --region us-central1 --project ac215-group8`
prints the same lines as plain text, newest last; add `--limit` or `--log-filter`.

## Sample queries

**All errors:**
```
resource.type="cloud_run_revision"
resource.labels.service_name="climate-data-rescue"
severity>=ERROR
```

**Slow requests (>1 s), detection aside:**
```
resource.type="cloud_run_revision"
resource.labels.service_name="climate-data-rescue"
jsonPayload.duration_ms>1000
jsonPayload.path!="/api/detect"
```

**Upload failures:**
```
resource.type="cloud_run_revision"
resource.labels.service_name="climate-data-rescue"
jsonPayload.message=~"^Upload of .* failed$"
```

**Requests for a specific endpoint:**
```
resource.type="cloud_run_revision"
resource.labels.service_name="climate-data-rescue"
jsonPayload.path="/api/detect"
```

**Trace a single request by ID:**
```
resource.type="cloud_run_revision"
resource.labels.service_name="climate-data-rescue"
jsonPayload.request_id="a1b2c3d4"
```

**Requests the platform refused or that never reached the app** (Cloud Run's own request log):
```
resource.type="cloud_run_revision"
resource.labels.service_name="climate-data-rescue"
logName:"requests"
httpRequest.status>=400
```

## Monitoring dashboard

The Cloud Monitoring dashboard **Climate Data Rescue — API** contains four tiles:

1. **API Error Rate** — errors per minute from the `api-error-rate` log-based metric.
2. **API Request Latency** — p50 and p95 latency from the `api-latency` log-based metric.
3. **Container CPU Utilization** — p95 of `run.googleapis.com/container/cpu/utilizations`, as a
   fraction of the 2 vCPU limit.
4. **Container Memory Utilization** — p95 of `run.googleapis.com/container/memory/utilizations`,
   as a fraction of the 2 GiB limit.
5. **GKE: Container CPU** and **GKE: Container Memory** — each pod's
   `kubernetes.io/container/cpu/limit_utilization` and `.../memory/limit_utilization`.

The first two charts draw the cluster's pods and Cloud Run as separate lines; charts 3 and 4 are
Cloud Run's.

Access it at: **Monitoring → Dashboards → Climate Data Rescue — API**
(`https://console.cloud.google.com/monitoring/dashboards?project=ac215-group8`). The service's
own **Metrics** tab in Cloud Run shows request count, latency, instance count and billable time
without any setup.

To recreate the dashboard from the definition:

```bash
gcloud monitoring dashboards create \
  --project=ac215-group8 \
  --config-from-file=monitoring/dashboard.json
```

and the two log-based metrics, if they are missing:

```bash
gcloud logging metrics create api-error-rate --project=ac215-group8 \
  --description="ERROR log lines from the API" \
  --log-filter='((resource.type="cloud_run_revision" resource.labels.service_name="climate-data-rescue") OR (resource.type="k8s_container" resource.labels.container_name="climate-data-rescue")) jsonPayload.severity="ERROR"'
gcloud logging metrics create api-latency --project=ac215-group8 \
  --description="Request duration from jsonPayload.duration_ms" \
  --log-filter='((resource.type="cloud_run_revision" resource.labels.service_name="climate-data-rescue") OR (resource.type="k8s_container" resource.labels.container_name="climate-data-rescue")) jsonPayload.duration_ms>0'
```

## Local development

Structured JSON logs go to stdout in local dev too. Set `LOG_LEVEL=debug` for verbose output:

```bash
LOG_LEVEL=debug uv run uvicorn src.backend.app:app --reload
```

Every response includes an `X-Request-ID` header that matches the `request_id` in logs, making it
easy to correlate a browser request with its server-side log entry.

#!/usr/bin/env bash
# Builds the app image with Cloud Build and deploys it to Cloud Run, creating what is missing on
# the way: the Artifact Registry repo, the uploads bucket, the API key secret and the runtime
# service account. Needs gcloud logged in as a project owner; no local Docker.
set -euo pipefail

PROJECT_ID="ac215-group8"
REGION="us-central1"
SERVICE="climate-data-rescue"
REPO_NAME="climate-data-rescue"
# Tagged by commit, as CI does, so a deploy always makes a new revision and never reuses :latest.
TAG="$(git rev-parse HEAD)"
IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO_NAME}/app:${TAG}"
BUCKET_NAME="ac215-group8-climate-uploads"
KEY_SECRET="climate-data-rescue-api-keys"
RUN_SA="climate-data-rescue-run"
RUN_SA_EMAIL="${RUN_SA}@${PROJECT_ID}.iam.gserviceaccount.com"

echo "==> Setting project to ${PROJECT_ID}"
gcloud config set project "${PROJECT_ID}"

echo "==> Enabling required APIs"
gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  secretmanager.googleapis.com \
  artifactregistry.googleapis.com \
  storage.googleapis.com \
  logging.googleapis.com \
  monitoring.googleapis.com

echo "==> Creating Artifact Registry repo (if not exists)"
gcloud artifacts repositories create "${REPO_NAME}" \
  --repository-format=docker \
  --location="${REGION}" \
  --description="Climate Data Rescue images" \
  2>/dev/null || true

# gsutil, not `gcloud storage`: the latter crashes in some gcloud installs (bundled-python ssl).
echo "==> Creating GCS bucket (if not exists)"
gsutil mb -p "${PROJECT_ID}" -l "${REGION}" -b on "gs://${BUCKET_NAME}" 2>/dev/null || true
gsutil pap set enforced "gs://${BUCKET_NAME}"

echo "==> Applying bucket CORS and lifecycle rules"
gsutil cors set gcs-cors.json "gs://${BUCKET_NAME}"
gsutil lifecycle set gcs-lifecycle.json "gs://${BUCKET_NAME}"

echo "==> Creating the runtime service account (if not exists)"
gcloud iam service-accounts create "${RUN_SA}" \
  --display-name="Cloud Run: ${SERVICE}" 2>/dev/null || true
gsutil iam ch "serviceAccount:${RUN_SA_EMAIL}:objectUser" "gs://${BUCKET_NAME}"

echo "==> Creating the API key secret (if not exists)"
if ! gcloud secrets describe "${KEY_SECRET}" >/dev/null 2>&1; then
  openssl rand -hex 24 | tr -d '\n' \
    | gcloud secrets create "${KEY_SECRET}" --replication-policy=user-managed --locations="${REGION}" --data-file=-
fi
gcloud secrets add-iam-policy-binding "${KEY_SECRET}" \
  --member="serviceAccount:${RUN_SA_EMAIL}" \
  --role=roles/secretmanager.secretAccessor --format=none
echo "    Read the key with: gcloud secrets versions access latest --secret ${KEY_SECRET}"

echo "==> Building ${IMAGE} with Cloud Build"
gcloud builds submit --tag "${IMAGE}" --timeout=30m .

echo "==> Deploying to Cloud Run"
sed "s#${REPO_NAME}/app:latest#${REPO_NAME}/app:${TAG}#" cloudrun/service.yaml \
  | gcloud run services replace - --region="${REGION}"

echo "==> Letting anyone call the service (the API key still guards detect and upload)"
gcloud run services add-iam-policy-binding "${SERVICE}" \
  --region="${REGION}" --member=allUsers --role=roles/run.invoker --format=none

URL="$(gcloud run services describe "${SERVICE}" --region="${REGION}" --format='value(status.url)')"
echo "==> Checking ${URL}/health"
curl -fsS "${URL}/health"
echo
echo "==> Serving at ${URL}"

#!/usr/bin/env bash
set -euo pipefail

PROJECT_ID="ac215-group8"
REGION="us-central1"
ZONE="${REGION}-a"
CLUSTER_NAME="climate-data-rescue"
REPO_NAME="climate-data-rescue"
# Tagged by commit, as CI does, so a deploy always rolls the pod and never reuses a stale :latest.
TAG="$(git rev-parse HEAD)"
IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO_NAME}/app:${TAG}"
BUCKET_NAME="ac215-group8-climate-uploads"
KEY_SECRET="climate-data-rescue-api-keys"

echo "==> Setting project to ${PROJECT_ID}"
gcloud config set project "${PROJECT_ID}"

echo "==> Enabling required APIs"
gcloud services enable \
  container.googleapis.com \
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

echo "==> Creating GCS bucket (if not exists)"
gcloud storage buckets create "gs://${BUCKET_NAME}" \
  --project="${PROJECT_ID}" \
  --location="${REGION}" \
  --default-storage-class=STANDARD \
  --uniform-bucket-level-access \
  --public-access-prevention \
  2>/dev/null || true

echo "==> Applying bucket CORS and lifecycle rules"
gcloud storage buckets update "gs://${BUCKET_NAME}" \
  --cors-file=gcs-cors.json \
  --lifecycle-file=gcs-lifecycle.json

echo "==> Configuring Docker auth"
gcloud auth configure-docker "${REGION}-docker.pkg.dev" --quiet

echo "==> Building Docker image"
docker build --platform linux/amd64 -t "${IMAGE}" .

echo "==> Pushing image"
docker push "${IMAGE}"

echo "==> Creating GKE cluster (if not exists)"
gcloud container clusters create "${CLUSTER_NAME}" \
  --zone="${ZONE}" \
  --num-nodes=1 \
  --machine-type=e2-standard-2 \
  --disk-size=20 \
  --workload-pool="${PROJECT_ID}.svc.id.goog" \
  --workload-metadata=GKE_METADATA \
  2>/dev/null || true

echo "==> Letting the app's KSA write uploads (Workload Identity)"
PROJECT_NUMBER="$(gcloud projects describe "${PROJECT_ID}" --format='value(projectNumber)')"
gcloud storage buckets add-iam-policy-binding "gs://${BUCKET_NAME}" \
  --member="principal://iam.googleapis.com/projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${PROJECT_ID}.svc.id.goog/subject/ns/default/sa/climate-data-rescue" \
  --role=roles/storage.objectUser >/dev/null

echo "==> Getting cluster credentials"
gcloud container clusters get-credentials "${CLUSTER_NAME}" --zone="${ZONE}"

echo "==> Creating the API key secret (if not exists)"
if ! kubectl get secret "${KEY_SECRET}" >/dev/null 2>&1; then
  kubectl create secret generic "${KEY_SECRET}" --from-literal=API_KEYS="$(openssl rand -hex 24)"
fi
echo "    Read the key with: kubectl get secret ${KEY_SECRET} -o jsonpath='{.data.API_KEYS}' | base64 -d"

echo "==> Deploying to GKE"
kubectl kustomize k8s/ \
  | sed "s#${REPO_NAME}/app:latest#${REPO_NAME}/app:${TAG}#" \
  | kubectl apply -f -

echo "==> Waiting for rollout"
kubectl rollout status deployment/climate-data-rescue --timeout=180s

echo "==> Fetching external IP (Ctrl-C once you see it)"
kubectl get svc climate-data-rescue -w

#!/usr/bin/env bash
# Builds the app image with Cloud Build and deploys it to the GKE cluster and to Cloud Run,
# creating what is missing on the way: the Artifact Registry repo, the uploads bucket, the API key
# secret, the runtime service account, the cluster and its address. Needs gcloud logged in as a
# project owner, kubectl and gke-gcloud-auth-plugin; no local Docker.
set -euo pipefail

# gcloud installs the plugin beside itself, which is not always on PATH.
PATH="${PATH}:$(gcloud info --format='value(installation.sdk_root)')/bin"

PROJECT_ID="ac215-group8"
REGION="us-central1"
ZONE="${REGION}-a"
CLUSTER_NAME="climate-data-rescue"
ADDRESS_NAME="climate-data-rescue"
SERVICE="climate-data-rescue"
REPO_NAME="climate-data-rescue"
# Tagged by commit, as CI does, so a deploy always rolls the pods and makes a new revision, and
# never reuses :latest.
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
  container.googleapis.com \
  compute.googleapis.com \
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
  --display-name="App runtime: ${SERVICE}" 2>/dev/null || true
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

echo "==> Reserving the cluster's address (if not exists)"
gcloud compute addresses create "${ADDRESS_NAME}" --region="${REGION}" 2>/dev/null || true
ADDRESS="$(gcloud compute addresses describe "${ADDRESS_NAME}" --region="${REGION}" --format='value(address)')"
if ! grep -q "loadBalancerIP: ${ADDRESS}$" k8s/service.yaml; then
  echo "k8s/service.yaml does not pin ${ADDRESS}: set loadBalancerIP to it and rerun" >&2
  exit 1
fi

# Two nodes: one holds the usual two replicas and a rolling update's extra pod, the second makes
# room to scale up by hand.
echo "==> Creating the GKE cluster (if not exists)"
if ! gcloud container clusters describe "${CLUSTER_NAME}" --zone="${ZONE}" >/dev/null 2>&1; then
  gcloud container clusters create "${CLUSTER_NAME}" \
    --zone="${ZONE}" \
    --num-nodes=2 \
    --machine-type=e2-standard-2 \
    --disk-size=20 \
    --workload-pool="${PROJECT_ID}.svc.id.goog" \
    --workload-metadata=GKE_METADATA
fi

echo "==> Letting the app's KSA act as ${RUN_SA_EMAIL} (Workload Identity)"
gcloud iam service-accounts add-iam-policy-binding "${RUN_SA_EMAIL}" \
  --member="serviceAccount:${PROJECT_ID}.svc.id.goog[default/climate-data-rescue]" \
  --role=roles/iam.workloadIdentityUser --format=none

echo "==> Getting cluster credentials"
gcloud container clusters get-credentials "${CLUSTER_NAME}" --zone="${ZONE}"

# Secret Manager holds the key; the cluster gets a copy, so both deployments accept the same one.
echo "==> Copying the API key into the cluster"
kubectl create secret generic "${KEY_SECRET}" \
  --from-literal=API_KEYS="$(gcloud secrets versions access latest --secret "${KEY_SECRET}")" \
  --dry-run=client -o yaml | kubectl apply -f -

echo "==> Deploying to GKE"
kubectl kustomize k8s/ \
  | sed "s#${REPO_NAME}/app:latest#${REPO_NAME}/app:${TAG}#" \
  | kubectl apply -f -
kubectl rollout status deployment/climate-data-rescue --timeout=300s

echo "==> Checking http://${ADDRESS}/health"
curl -fsS --retry 12 --retry-delay 10 --retry-all-errors "http://${ADDRESS}/health"
echo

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
echo "==> Serving at http://${ADDRESS} (GKE) and ${URL} (Cloud Run)"

#!/usr/bin/env bash
# Set up GCS infrastructure for Label Studio: a service account, a label bucket, and CORS.
# Run once from the repo root. Idempotent (re-running is safe).
set -euo pipefail

PROJECT_ID="ac215-group8"
REGION="us-central1"
SA_NAME="label-studio"
SA_EMAIL="${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
LABEL_BUCKET="gs://ac215-group8-label-studio"
KEY_PATH="../secrets/label-studio-sa.json"
CORS_FILE="label-studio-cors.json"

echo "==> Setting project to ${PROJECT_ID}"
gcloud config set project "${PROJECT_ID}"

echo "==> Creating service account (if not exists)"
gcloud iam service-accounts create "${SA_NAME}" \
  --display-name="Label Studio" \
  2>/dev/null || true

echo "==> Creating label bucket (if not exists)"
gsutil mb -p "${PROJECT_ID}" -l "${REGION}" -c STANDARD -b on \
  "${LABEL_BUCKET}" \
  2>/dev/null || true

echo "==> Granting Object Admin on label bucket"
gsutil iam ch "serviceAccount:${SA_EMAIL}:objectAdmin" "${LABEL_BUCKET}"

# Label Studio reads the bucket itself (storage.buckets.get) when it adds the storage and when it
# signs each image URL; Object Admin covers only objects.
echo "==> Granting Legacy Bucket Reader on label bucket"
gsutil iam ch "serviceAccount:${SA_EMAIL}:legacyBucketReader" "${LABEL_BUCKET}"

echo "==> Applying CORS for localhost:8080 on label bucket"
gsutil cors set "${CORS_FILE}" "${LABEL_BUCKET}"

echo "==> Creating service account key"
mkdir -p "$(dirname "${KEY_PATH}")"
if [ -f "${KEY_PATH}" ]; then
  echo "    key already exists at ${KEY_PATH}, skipping"
else
  gcloud iam service-accounts keys create "${KEY_PATH}" \
    --iam-account="${SA_EMAIL}"
  echo "    key saved to ${KEY_PATH}"
fi

echo "==> Done. Upload the images and run setup --gcs-bucket (see src/labeling/README.md)."

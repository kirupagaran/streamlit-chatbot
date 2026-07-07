#!/usr/bin/env bash
# Deploy the Streamlit chatbot (Gemini 2.5 Flash on Vertex AI) to Cloud Run.
#
# Prereqs (run once):
#   gcloud auth login
#   gcloud config set project YOUR_PROJECT_ID
#   gcloud services enable run.googleapis.com aiplatform.googleapis.com \
#       artifactregistry.googleapis.com cloudbuild.googleapis.com
#
# Auth to Vertex AI is via the Cloud Run runtime service account (ADC) — there
# is no API key. Grant that service account permission to call Vertex AI:
#   PROJECT_ID=$(gcloud config get-value project)
#   PROJECT_NUMBER=$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')
#   gcloud projects add-iam-policy-binding "$PROJECT_ID" \
#       --member="serviceAccount:${PROJECT_NUMBER}-compute@developer.gserviceaccount.com" \
#       --role="roles/aiplatform.user"

set -euo pipefail

SERVICE="${SERVICE:-streamlit-chatbot}"
REGION="${REGION:-australia-southeast1}"  # Cloud Run region (where the app runs)
VERTEX_LOCATION="${VERTEX_LOCATION:-australia-southeast1}"  # Vertex AI location for the model
PROJECT_ID="$(gcloud config get-value project 2>/dev/null)"

# --source builds the image with Cloud Build from the Dockerfile — no local
# Docker daemon required.
gcloud run deploy "$SERVICE" \
  --source . \
  --region "$REGION" \
  --allow-unauthenticated \
  --set-env-vars "GOOGLE_GENAI_USE_VERTEXAI=true,GOOGLE_CLOUD_PROJECT=${PROJECT_ID},GOOGLE_CLOUD_LOCATION=${VERTEX_LOCATION}"

# For a WebSocket-friendly, warm deployment (recommended for Streamlit):
#   gcloud run services update "$SERVICE" --region "$REGION" \
#       --min-instances=1 --session-affinity

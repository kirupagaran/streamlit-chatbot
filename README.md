# Context-aware chatbot (Streamlit + Gemini 2.5 Flash on Vertex AI + Cloud Run)

A Python Streamlit chatbot that reads reference material you supply and answers
user questions grounded in it. Powered by **Gemini 2.5 Flash on Vertex AI**
(via the `google-genai` SDK, streaming) and packaged to run as a container on
Google Cloud Run.

## How it works

- Every `.txt` / `.md` / `.markdown` / `.rst` file under `context/` is loaded at
  startup and injected as the model's **system instruction**.
- The model is instructed to answer only from the provided context and to say
  when an answer isn't covered.
- Conversation history is kept per browser session and replayed to the model
  each turn.
- Auth is via **Application Default Credentials** — no API key. Locally you use
  your own `gcloud` credentials; on Cloud Run the runtime service account is
  used automatically.

## Add your own context

Drop your documents into `context/` (delete `sample.md`), then redeploy. To
point at a different directory, set the `CONTEXT_DIR` environment variable.

## Run locally

```bash
pip install -r requirements.txt

# Authenticate to Vertex AI with your own account:
gcloud auth application-default login

export GOOGLE_GENAI_USE_VERTEXAI=true
export GOOGLE_CLOUD_PROJECT=YOUR_PROJECT_ID
export GOOGLE_CLOUD_LOCATION=global        # or a region like us-central1

streamlit run app.py
```

Open http://localhost:8501.

## Run in Docker locally

Vertex AI needs credentials inside the container. Mount your ADC file in:

```bash
docker build -t streamlit-chatbot .
docker run -p 8080:8080 \
  -e GOOGLE_GENAI_USE_VERTEXAI=true \
  -e GOOGLE_CLOUD_PROJECT=YOUR_PROJECT_ID \
  -e GOOGLE_CLOUD_LOCATION=global \
  -e GOOGLE_APPLICATION_CREDENTIALS=/tmp/adc.json \
  -v "$HOME/.config/gcloud/application_default_credentials.json:/tmp/adc.json:ro" \
  streamlit-chatbot
```

Open http://localhost:8080. (On Cloud Run no credential file is needed — the
service account provides ADC automatically.)

## Build for Google Cloud Run

To build and push an image to Google Artifact Registry:

```bash
# Set your project and registry details
PROJECT_ID=your-project-id
REGION=australia-southeast1
REPO=chatbot-repo

# Build for Cloud Run (linux/amd64 platform)
docker build \
  --platform linux/amd64 \
  -t ${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}/streamlit-chatbot:latest \
  .

# Push to Artifact Registry
docker push ${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}/streamlit-chatbot:latest

# Deploy from the pushed image
gcloud run deploy streamlit-chatbot \
  --image ${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}/streamlit-chatbot:latest \
  --region ${REGION} \
  --allow-unauthenticated \
  --set-env-vars "GOOGLE_CLOUD_PROJECT=${PROJECT_ID},GOOGLE_CLOUD_LOCATION=${REGION}"
```

Alternatively, use `./deploy.sh` which builds and deploys via Cloud Build (no local Docker daemon required).

## Deploy to Google Cloud Run

One-time setup and the deploy command are in [`deploy.sh`](./deploy.sh):

```bash
gcloud config set project YOUR_PROJECT_ID
gcloud services enable run.googleapis.com aiplatform.googleapis.com \
    artifactregistry.googleapis.com cloudbuild.googleapis.com

# Grant the Cloud Run runtime service account access to Vertex AI:
PROJECT_ID=$(gcloud config get-value project)
PROJECT_NUMBER=$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')
gcloud projects add-iam-policy-binding "$PROJECT_ID" \
    --member="serviceAccount:${PROJECT_NUMBER}-compute@developer.gserviceaccount.com" \
    --role="roles/aiplatform.user"

./deploy.sh
```

`deploy.sh` uses `gcloud run deploy --source .`, which builds the image with
Cloud Build (no local Docker needed) and injects the Vertex AI env vars. No API
key or Secret Manager secret is required.

### Notes for Cloud Run

- The container binds `0.0.0.0:$PORT` (Cloud Run sets `$PORT`, default 8080).
- Streamlit's CORS/XSRF protection is disabled in the container because Cloud
  Run terminates TLS and proxies requests; leaving them on rejects the proxied
  traffic.
- `GOOGLE_CLOUD_LOCATION=global` is the recommended Vertex AI location; switch
  to a region (e.g. `us-central1`) via the `VERTEX_LOCATION` variable in
  `deploy.sh` if you have data-residency requirements.
- Streamlit keeps a WebSocket open to the browser. Cloud Run supports this, but
  set **min instances = 1** and **session affinity** to avoid cold-start
  disconnects across instances:
  `gcloud run services update streamlit-chatbot --min-instances=1 --session-affinity`.

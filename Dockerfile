FROM python:3.12-slim

# Streamlit and the SDK are pure-Python; no build toolchain needed.
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Cloud Run injects $PORT (defaults to 8080). Streamlit must bind 0.0.0.0.
ENV PORT=8080
EXPOSE 8080

# Route the Gen AI SDK to Vertex AI. GOOGLE_CLOUD_PROJECT / GOOGLE_CLOUD_LOCATION
# are supplied at deploy time (see deploy.sh); auth is via ADC / the runtime
# service account, so no API key is baked into the image.
ENV GOOGLE_GENAI_USE_VERTEXAI=true

# Shell form so $PORT is expanded at runtime. CORS/XSRF off — Cloud Run
# terminates TLS and proxies to the container; the built-in checks otherwise
# reject the proxied requests.
CMD streamlit run app.py \
    --server.port=$PORT \
    --server.address=0.0.0.0 \
    --server.headless=true \
    --server.enableCORS=false \
    --server.enableXsrfProtection=false \
    --browser.gatherUsageStats=false

"""Streamlit context-aware chatbot backed by Gemini 2.5 Flash on Vertex AI.

The bot loads every file under ./context, injects it as the model's system
instruction, and answers user questions grounded in that context. Designed to
run as a container on Google Cloud Run — it binds to $PORT and authenticates to
Vertex AI via Application Default Credentials (the Cloud Run runtime service
account), so no API key is needed.
"""

from __future__ import annotations

import os
from pathlib import Path

import streamlit as st
from google import genai
from google.genai import types
from google.genai.errors import APIError

MODEL = "gemini-2.5-flash"
MAX_OUTPUT_TOKENS = 8000
CONTEXT_DIR = Path(os.environ.get("CONTEXT_DIR", "context"))
# File types we treat as readable context.
CONTEXT_GLOBS = ("*.txt", "*.md", "*.markdown", "*.rst")

# Vertex AI location. "global" is the recommended default; override with the
# GOOGLE_CLOUD_LOCATION env var (e.g. us-central1) if you need a region.
LOCATION = os.environ.get("GOOGLE_CLOUD_LOCATION", "global")
PROJECT = os.environ.get("GOOGLE_CLOUD_PROJECT")

SYSTEM_PREAMBLE = (
    "You are a helpful assistant that answers questions using ONLY the "
    "reference context provided below. If the answer is not contained in the "
    "context, say so plainly rather than guessing. Cite the relevant file name "
    "when it helps the user trust the answer.\n\n"
    "=== BEGIN REFERENCE CONTEXT ===\n"
)
SYSTEM_POSTAMBLE = "\n=== END REFERENCE CONTEXT ==="


@st.cache_data(show_spinner=False)
def load_context() -> str:
    """Read and concatenate every context file into one labeled blob.

    Cached so the (potentially large) disk read happens once per container,
    not on every Streamlit rerun.
    """
    if not CONTEXT_DIR.exists():
        return ""

    parts: list[str] = []
    for path in sorted(CONTEXT_DIR.rglob("*")):
        if not path.is_file():
            continue
        if not any(path.match(pattern) for pattern in CONTEXT_GLOBS):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        rel = path.relative_to(CONTEXT_DIR)
        parts.append(f"# File: {rel}\n{text}")

    return "\n\n".join(parts)


@st.cache_resource(show_spinner=False)
def get_client() -> genai.Client:
    """One Vertex AI Gen AI client per container.

    Auth is via Application Default Credentials: `gcloud auth
    application-default login` locally, or the runtime service account on
    Cloud Run. No API key involved.
    """
    return genai.Client(vertexai=True, project=PROJECT, location=LOCATION)


def to_contents(messages: list[dict]) -> list[types.Content]:
    """Map the Streamlit chat history to Gemini `contents`.

    Gemini uses the role "model" for assistant turns (not "assistant").
    """
    role_map = {"user": "user", "assistant": "model"}
    return [
        types.Content(
            role=role_map[m["role"]],
            parts=[types.Part.from_text(text=m["content"])],
        )
        for m in messages
    ]


def stream_answer(client: genai.Client, system_text: str, messages: list[dict]):
    """Yield answer text chunks as the model streams them."""
    config = types.GenerateContentConfig(
        system_instruction=system_text,
        max_output_tokens=MAX_OUTPUT_TOKENS,
    )
    for chunk in client.models.generate_content_stream(
        model=MODEL,
        contents=to_contents(messages),
        config=config,
    ):
        if chunk.text:
            yield chunk.text


def main() -> None:
    st.set_page_config(page_title="Context Chatbot", page_icon="💬")
    st.title("💬 Context-aware chatbot")

    context = load_context()
    if not context:
        st.warning(
            f"No context files found under `{CONTEXT_DIR}/`. Add `.txt`/`.md` "
            "files there (or set the CONTEXT_DIR env var) and redeploy."
        )
    else:
        st.caption(f"Grounded in {len(context):,} characters of reference context.")

    if not PROJECT:
        st.error(
            "GOOGLE_CLOUD_PROJECT is not set. Set it to your GCP project ID "
            "(Cloud Run can inject it automatically via --set-env-vars)."
        )
        st.stop()

    system_text = SYSTEM_PREAMBLE + context + SYSTEM_POSTAMBLE

    # Conversation history persists across reruns for this browser session.
    if "messages" not in st.session_state:
        st.session_state.messages = []

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    prompt = st.chat_input("Ask a question about the context…")
    if not prompt:
        return

    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    client = get_client()

    with st.chat_message("assistant"):
        try:
            answer = st.write_stream(
                stream_answer(client, system_text, st.session_state.messages)
            )
        except APIError as exc:
            answer = f"⚠️ Vertex AI error: {exc}"
            st.error(answer)

    st.session_state.messages.append({"role": "assistant", "content": answer})


if __name__ == "__main__":
    main()

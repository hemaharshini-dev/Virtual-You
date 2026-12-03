"""
generate.py — prompt builder with forced [1][2] citations and abstention, Groq/Ollama adapter
"""

import os
import json
from pathlib import Path
from typing import Iterator

# Load .env from project root so GROQ_API_KEY is available locally.
# In production (Docker / CI) the key is passed as a real env var.
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")

# Model used for generation. Check available models at console.groq.com/docs/models.
# Updated to gpt-oss-20b — fast, free tier, good instruction following.
GROQ_MODEL = "openai/gpt-oss-20b"
OLLAMA_MODEL = "llama3"
OLLAMA_BASE_URL = "http://localhost:11434"

SYSTEM_PROMPT = """You are a helpful assistant answering questions about a person's professional background.

Rules:
1. Answer ONLY using the provided context chunks.
2. Cite every factual claim with [1], [2], etc. matching the chunk numbers given.
3. If the context does not contain enough information to answer, respond with exactly:
   "I don't have enough information in the provided documents to answer this."
4. Do not invent facts, dates, numbers, or company names.
5. Be concise and direct."""


def _build_context_block(chunks: list[dict]) -> str:
    lines = []
    for i, chunk in enumerate(chunks, 1):
        lines.append(f"[{i}] Source: {chunk['doc_id']} › {chunk['section']}")
        lines.append(chunk["text"])
        lines.append("")
    return "\n".join(lines)


def _build_messages(query: str, chunks: list[dict]) -> list[dict]:
    context = _build_context_block(chunks)
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Context:\n{context}\n\nQuestion: {query}"},
    ]


# ── Groq ─────────────────────────────────────────────────────────────────────

def _generate_groq(messages: list[dict], stream: bool = False):
    from groq import Groq
    client = Groq(api_key=os.environ["GROQ_API_KEY"])
    response = client.chat.completions.create(
        model=GROQ_MODEL,
        messages=messages,
        stream=stream,
        temperature=0.2,
        max_completion_tokens=1024,
        reasoning_effort="low",
    )
    if stream:
        for chunk in response:
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta
    else:
        yield response.choices[0].message.content


# ── Ollama ────────────────────────────────────────────────────────────────────

def _generate_ollama(messages: list[dict], stream: bool = False):
    import urllib.request
    payload = json.dumps({
        "model": OLLAMA_MODEL,
        "messages": messages,
        "stream": stream,
        "options": {"temperature": 0.2, "num_predict": 512},
    }).encode()
    req = urllib.request.Request(
        f"{OLLAMA_BASE_URL}/api/chat",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as resp:
        if stream:
            for line in resp:
                obj = json.loads(line.decode())
                content = obj.get("message", {}).get("content", "")
                if content:
                    yield content
                if obj.get("done"):
                    break
        else:
            data = json.loads(resp.read())
            yield data["message"]["content"]


# ── Public API ────────────────────────────────────────────────────────────────

def generate(
    query: str,
    chunks: list[dict],
    low_confidence: bool = False,
    stream: bool = False,
    backend: str = "auto",
) -> Iterator[str]:
    """
    Generate an answer with citations.
    Yields text chunks (for streaming) or a single string.
    backend: "groq" | "ollama" | "auto" (groq if GROQ_API_KEY set, else ollama)
    """
    if low_confidence or not chunks:
        yield "I don't have enough information in the provided documents to answer this."
        return

    messages = _build_messages(query, chunks)

    if backend == "auto":
        backend = "groq" if os.environ.get("GROQ_API_KEY") else "ollama"

    if backend == "groq":
        yield from _generate_groq(messages, stream=stream)
    else:
        yield from _generate_ollama(messages, stream=stream)

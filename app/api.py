"""
api.py — FastAPI: /ingest  /query  /evals/results
"""

import json
import tempfile
from pathlib import Path

from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ingest import ingest_file, ingest_directory, get_all_summaries
from retrieve import retrieve
from generate import generate

app = FastAPI(title="Virtual You API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DEMO_DATA_DIR = Path(__file__).parent.parent / "data" / "demo"
EVALS_RESULTS_DIR = Path(__file__).parent.parent / "evals" / "results"


# ── /ingest ───────────────────────────────────────────────────────────────────

@app.post("/api/ingest/demo")
def ingest_demo():
    """Ingest the demo corpus (synthetic persona docs)."""
    results = ingest_directory(DEMO_DATA_DIR)
    return {"status": "ok", "files": results}


@app.post("/api/ingest/upload")
async def ingest_upload(file: UploadFile = File(...)):
    """Upload and ingest a single .md, .pdf, or .txt file."""
    suffix = Path(file.filename).suffix
    if suffix not in {".md", ".pdf", ".txt"}:
        raise HTTPException(400, "Only .md, .pdf, and .txt files are supported.")
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(await file.read())
        tmp_path = Path(tmp.name)
    result = ingest_file(tmp_path)
    tmp_path.unlink(missing_ok=True)
    return {
        "status":   "ok",
        "filename": file.filename,
        "chunks":   len(result["chunks"]),
        "summary":  result["summary"],
    }


@app.get("/api/library/summaries")
def library_summaries():
    """Return all cached doc summaries for the Library page."""
    return get_all_summaries()


# ── /query ────────────────────────────────────────────────────────────────────

class QueryRequest(BaseModel):
    query: str
    top_k: int = 5
    stream: bool = True
    backend: str = "auto"


@app.post("/api/query")
def query(req: QueryRequest):
    result = retrieve(req.query, top_k=req.top_k)
    chunks = result["chunks"]
    low_confidence = result["low_confidence"]

    sources = [
        {
            "index":   i + 1,
            "doc_id":  c["doc_id"],
            "section": c["section"],
            "text":    c["text"],
            "score":   round(c.get("rerank_score", c.get("rrf_score", 0)), 4),
        }
        for i, c in enumerate(chunks)
    ]

    if req.stream:
        def event_stream():
            # First emit sources as a metadata event
            yield f"data: {json.dumps({'type': 'sources', 'sources': sources})}\n\n"
            for token in generate(req.query, chunks, low_confidence, stream=True, backend=req.backend):
                yield f"data: {json.dumps({'type': 'token', 'text': token})}\n\n"
            yield f"data: {json.dumps({'type': 'done', 'low_confidence': low_confidence})}\n\n"

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    # Non-streaming
    answer = "".join(generate(req.query, chunks, low_confidence, stream=False, backend=req.backend))
    return {
        "answer":         answer,
        "sources":        sources,
        "low_confidence": low_confidence,
    }


# ── /evals/results ────────────────────────────────────────────────────────────

@app.get("/api/evals/results")
def evals_results():
    """Return all eval run results for the dashboard."""
    if not EVALS_RESULTS_DIR.exists():
        return []
    runs = []
    for f in sorted(EVALS_RESULTS_DIR.glob("*.json")):
        runs.append(json.loads(f.read_text()))
    return runs


@app.get("/api/evals/results/latest")
def evals_latest():
    files = sorted(EVALS_RESULTS_DIR.glob("*.json")) if EVALS_RESULTS_DIR.exists() else []
    if not files:
        raise HTTPException(404, "No eval results found.")
    return json.loads(files[-1].read_text())


# ── serve built frontend (production) ────────────────────────────────────────

WEB_DIST = Path(__file__).parent.parent / "web" / "dist"
if WEB_DIST.exists():
    from fastapi.responses import FileResponse
    app.mount("/assets", StaticFiles(directory=str(WEB_DIST / "assets")), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(404)
        file = WEB_DIST / full_path
        if file.is_file():
            return FileResponse(file)
        return FileResponse(WEB_DIST / "index.html")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api:app", host="0.0.0.0", port=8000, reload=True)
